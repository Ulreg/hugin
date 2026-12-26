package main

import (
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strconv"
	"strings"
	"testing"
)

func TestHTTPProxyEnforcesSocketAndAuditsPort(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok"))
	}))
	defer upstream.Close()

	upstreamURL, err := url.Parse(upstream.URL)
	if err != nil {
		t.Fatalf("invalid upstream URL: %v", err)
	}
	upstreamPort, err := strconv.Atoi(upstreamURL.Port())
	if err != nil {
		t.Fatalf("invalid upstream port: %v", err)
	}

	registry := NewScopeRegistry([]ScopeEntry{
		{SID: "juice-shop", EngagementID: "engagement-1", Pattern: "127.0.0.1", ScopeType: "ip", Port: upstreamPort, Status: "active"},
	})
	var auditOutput bytes.Buffer
	proxy := NewProxy(&Authorizer{Registry: registry, Resolver: SystemResolver{}}, NewJSONLLogger(&auditOutput))

	request := httptest.NewRequest(http.MethodGet, upstream.URL, nil)
	request.TLS = &tls.ConnectionState{PeerCertificates: []*x509.Certificate{testCert("juice-shop")}}
	response := httptest.NewRecorder()
	proxy.ServeHTTP(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("expected approved socket response 200, got %d: %s", response.Code, response.Body.String())
	}

	wrongPort := upstreamPort + 1
	if wrongPort > 65535 {
		wrongPort = upstreamPort - 1
	}
	wrongRequest := httptest.NewRequest(http.MethodGet, fmt.Sprintf("http://127.0.0.1:%d/", wrongPort), nil)
	wrongRequest.TLS = &tls.ConnectionState{PeerCertificates: []*x509.Certificate{testCert("juice-shop")}}
	wrongResponse := httptest.NewRecorder()
	proxy.ServeHTTP(wrongResponse, wrongRequest)
	if wrongResponse.Code != http.StatusForbidden {
		t.Fatalf("expected wrong port response 403, got %d", wrongResponse.Code)
	}

	lines := strings.Split(strings.TrimSpace(auditOutput.String()), "\n")
	if len(lines) != 2 {
		t.Fatalf("expected two audit events, got %d: %s", len(lines), auditOutput.String())
	}
	var allowedEvent AuditEvent
	if err := json.Unmarshal([]byte(lines[0]), &allowedEvent); err != nil {
		t.Fatalf("invalid allowed audit event: %v", err)
	}
	if allowedEvent.Decision != "ALLOWED" || allowedEvent.TargetPort != upstreamPort || allowedEvent.TargetIP != "127.0.0.1" || allowedEvent.MatchedSID != "juice-shop" {
		t.Fatalf("unexpected allowed audit event: %+v", allowedEvent)
	}
	var deniedEvent AuditEvent
	if err := json.Unmarshal([]byte(lines[1]), &deniedEvent); err != nil {
		t.Fatalf("invalid denied audit event: %v", err)
	}
	if deniedEvent.Decision != "DENIED" || deniedEvent.TargetPort != wrongPort {
		t.Fatalf("unexpected denied audit event: %+v", deniedEvent)
	}
}

func TestHTTPProxyRejectsInvalidPort(t *testing.T) {
	proxy := NewProxy(&Authorizer{Registry: NewScopeRegistry(nil), Resolver: SystemResolver{}}, nil)
	request := httptest.NewRequest(http.MethodGet, "http://127.0.0.1:0/", nil)
	response := httptest.NewRecorder()
	proxy.ServeHTTP(response, request)
	if response.Code != http.StatusBadRequest {
		t.Fatalf("expected invalid port response 400, got %d", response.Code)
	}
}
