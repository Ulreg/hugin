package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	"net"
	"net/http"
	"strconv"
	"time"
)

type IPResolver interface {
	LookupIP(ctx context.Context, host string) ([]net.IP, error)
}

type SystemResolver struct{}

func (SystemResolver) LookupIP(ctx context.Context, host string) ([]net.IP, error) {
	return net.DefaultResolver.LookupIP(ctx, "ip", host)
}

type Decision struct {
	Allowed     bool
	Host        string
	Port        int
	IPs         []string
	DialIP      string
	MatchedSIDs []string
	Reason      string
}

type Authorizer struct {
	Registry *ScopeRegistry
	Resolver IPResolver
}

func (a *Authorizer) Authorize(ctx context.Context, cert *x509.Certificate, targetHost string, port int) Decision {
	host := normalizeHost(targetHost)
	decision := Decision{Host: host, Port: port}
	if port < 1 || port > 65535 {
		decision.Reason = "invalid target port"
		return decision
	}

	sids, err := scopeSIDsFromCert(cert)
	if err != nil {
		decision.Reason = err.Error()
		return decision
	}
	entries, err := a.Registry.activeForSIDs(sids)
	if err != nil {
		decision.Reason = err.Error()
		return decision
	}
	entries = entriesForPort(entries, port)
	if len(entries) == 0 {
		decision.Reason = "target port is not covered by an active scope"
		return decision
	}

	var ips []net.IP
	if parsed := net.ParseIP(host); parsed != nil {
		ips = []net.IP{parsed}
	} else {
		ips, err = a.Resolver.LookupIP(ctx, host)
		if err != nil {
			decision.Reason = fmt.Sprintf("DNS resolution failed: %v", err)
			return decision
		}
	}
	if len(ips) == 0 {
		decision.Reason = "DNS resolution returned no addresses"
		return decision
	}

	hostAllowed := false
	matched := make(map[string]struct{})
	for _, entry := range entries {
		switch entry.ScopeType {
		case "domain":
			if net.ParseIP(host) == nil && domainMatches(entry.Pattern, host) {
				hostAllowed = true
				matched[entry.SID] = struct{}{}
			}
		case "ip", "cidr":
			for _, ip := range ips {
				if ipMatches(entry, ip) {
					if net.ParseIP(host) != nil {
						hostAllowed = true
					}
					matched[entry.SID] = struct{}{}
				}
			}
		}
	}
	if !hostAllowed {
		decision.Reason = "target host does not match an active domain, IP, or CIDR scope"
		return decision
	}

	for _, ip := range ips {
		ipAllowed := false
		for _, entry := range entries {
			if (entry.ScopeType == "ip" || entry.ScopeType == "cidr") && ipMatches(entry, ip) {
				ipAllowed = true
				matched[entry.SID] = struct{}{}
				break
			}
		}
		if !ipAllowed {
			decision.Reason = fmt.Sprintf("resolved IP %s is not covered by an active IP/CIDR scope", ip.String())
			return decision
		}
		decision.IPs = append(decision.IPs, ip.String())
	}

	for _, entry := range entries {
		if _, ok := matched[entry.SID]; ok {
			decision.MatchedSIDs = append(decision.MatchedSIDs, entry.SID)
		}
	}
	decision.Allowed = true
	decision.DialIP = decision.IPs[0]
	decision.Reason = "allowed"
	return decision
}

type Proxy struct {
	Authorizer *Authorizer
	Audit      AuditLogger
	Transport  *http.Transport
}

func NewProxy(authorizer *Authorizer, audit AuditLogger) *Proxy {
	return &Proxy{
		Authorizer: authorizer,
		Audit:      audit,
		Transport: &http.Transport{
			Proxy: nil,
			DialContext: (&net.Dialer{
				Timeout: 10 * time.Second,
			}).DialContext,
			TLSClientConfig: &tls.Config{MinVersion: tls.VersionTLS12},
		},
	}
}

func (p *Proxy) ServeHTTP(w http.ResponseWriter, req *http.Request) {
	if req.Method == http.MethodConnect {
		p.handleConnect(w, req)
		return
	}
	p.handleHTTP(w, req)
}

func (p *Proxy) peerCertificate(req *http.Request) *x509.Certificate {
	if req.TLS == nil || len(req.TLS.PeerCertificates) == 0 {
		return nil
	}
	return req.TLS.PeerCertificates[0]
}

func (p *Proxy) auditRequest(req *http.Request, cert *x509.Certificate, decision Decision) {
	if p.Audit == nil {
		return
	}
	event := AuditEvent{
		Action:     "EGRESS_DECISION",
		TargetHost: decision.Host,
		TargetPort: decision.Port,
		Decision:   "DENIED",
		Reason:     decision.Reason,
	}
	if decision.Allowed {
		event.Decision = "ALLOWED"
	}
	if cert != nil {
		event.SourceWorkerID = cert.Subject.CommonName
		event.CertSerial = cert.SerialNumber.String()
	}
	if len(decision.MatchedSIDs) > 0 {
		event.MatchedSID = decision.MatchedSIDs[0]
	}
	if len(decision.IPs) > 0 {
		event.TargetIP = decision.IPs[0]
	}
	_ = p.Audit.Log(event)
}

func (p *Proxy) handleConnect(w http.ResponseWriter, req *http.Request) {
	host, portText, err := net.SplitHostPort(req.Host)
	if err != nil {
		http.Error(w, "CONNECT requires host:port", http.StatusBadRequest)
		return
	}
	port, err := strconv.Atoi(portText)
	if err != nil || port < 1 || port > 65535 {
		http.Error(w, "invalid port", http.StatusBadRequest)
		return
	}

	cert := p.peerCertificate(req)
	decision := p.Authorizer.Authorize(req.Context(), cert, host, port)
	p.auditRequest(req, cert, decision)
	if !decision.Allowed {
		http.Error(w, "scope denied", http.StatusForbidden)
		return
	}

	upstream, err := (&net.Dialer{Timeout: 10 * time.Second}).DialContext(
		req.Context(),
		"tcp",
		net.JoinHostPort(decision.DialIP, strconv.Itoa(port)),
	)
	if err != nil {
		http.Error(w, "upstream connection failed", http.StatusBadGateway)
		return
	}

	hijacker, ok := w.(http.Hijacker)
	if !ok {
		upstream.Close()
		http.Error(w, "hijacking unsupported", http.StatusInternalServerError)
		return
	}
	client, _, err := hijacker.Hijack()
	if err != nil {
		upstream.Close()
		return
	}
	_, _ = fmt.Fprint(client, "HTTP/1.1 200 Connection Established\r\n\r\n")

	go func() {
		defer client.Close()
		defer upstream.Close()
		done := make(chan struct{}, 2)
		go func() {
			_, _ = io.Copy(upstream, client)
			done <- struct{}{}
		}()
		go func() {
			_, _ = io.Copy(client, upstream)
			done <- struct{}{}
		}()
		<-done
	}()
}

func (p *Proxy) handleHTTP(w http.ResponseWriter, req *http.Request) {
	if req.URL == nil || req.URL.Host == "" || req.URL.Scheme != "http" {
		http.Error(w, "absolute HTTP URI required", http.StatusBadRequest)
		return
	}

	portText := req.URL.Port()
	if portText == "" {
		portText = "80"
	}
	port, err := strconv.Atoi(portText)
	if err != nil || port < 1 || port > 65535 {
		http.Error(w, "invalid port", http.StatusBadRequest)
		return
	}

	cert := p.peerCertificate(req)
	decision := p.Authorizer.Authorize(req.Context(), cert, req.URL.Hostname(), port)
	p.auditRequest(req, cert, decision)
	if !decision.Allowed {
		http.Error(w, "scope denied", http.StatusForbidden)
		return
	}

	outReq := req.Clone(req.Context())
	outReq.RequestURI = ""
	outReq.URL.Scheme = "http"
	outReq.URL.Host = net.JoinHostPort(decision.DialIP, strconv.Itoa(port))
	outReq.Host = req.URL.Host
	outReq.Header.Del("Proxy-Authorization")
	outReq.Header.Del("Proxy-Connection")

	resp, err := p.Transport.RoundTrip(outReq)
	if err != nil {
		http.Error(w, "upstream request failed", http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()

	for key, values := range resp.Header {
		for _, value := range values {
			w.Header().Add(key, value)
		}
	}
	w.WriteHeader(resp.StatusCode)
	_, _ = io.Copy(w, resp.Body)
}
