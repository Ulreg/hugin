package main

import (
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"flag"
	"log"
	"net/http"
	"os"
)

func main() {
	listen := flag.String("listen", "127.0.0.1:8443", "mTLS proxy listen address")
	caCert := flag.String("ca-cert", "ca.crt", "internal CA certificate")
	serverCert := flag.String("cert", "proxy.crt", "proxy server certificate")
	serverKey := flag.String("key", "proxy.key", "proxy server private key")
	scopeFile := flag.String("scopes", "scopes.json", "JSON scope registry snapshot")
	auditFile := flag.String("audit", "audit.jsonl", "JSONL audit output")
	flag.Parse()

	caPEM, err := os.ReadFile(*caCert)
	if err != nil {
		log.Fatal(err)
	}
	clientCAs := x509.NewCertPool()
	if !clientCAs.AppendCertsFromPEM(caPEM) {
		log.Fatal("could not parse CA certificate")
	}

	scopeJSON, err := os.ReadFile(*scopeFile)
	if err != nil {
		log.Fatal(err)
	}
	var entries []ScopeEntry
	if err := json.Unmarshal(scopeJSON, &entries); err != nil {
		log.Fatal(err)
	}

	auditOutput, err := os.OpenFile(*auditFile, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		log.Fatal(err)
	}
	defer auditOutput.Close()

	registry := NewScopeRegistry(entries)
	authorizer := &Authorizer{Registry: registry, Resolver: SystemResolver{}}
	proxy := NewProxy(authorizer, NewJSONLLogger(auditOutput))

	server := &http.Server{
		Addr:    *listen,
		Handler: proxy,
		TLSConfig: &tls.Config{
			ClientAuth: tls.RequireAndVerifyClientCert,
			ClientCAs:  clientCAs,
			MinVersion: tls.VersionTLS12,
		},
	}
	log.Printf("ScopeSentry proxy listening on %s", *listen)
	log.Fatal(server.ListenAndServeTLS(*serverCert, *serverKey))
}
