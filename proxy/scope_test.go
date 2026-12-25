package main

import (
	"context"
	"crypto/x509"
	"errors"
	"net"
	"net/url"
	"testing"
)

type fakeResolver struct {
	ips []net.IP
	err error
}

func (f fakeResolver) LookupIP(context.Context, string) ([]net.IP, error) {
	return f.ips, f.err
}

func testCert(sids ...string) *x509.Certificate {
	cert := &x509.Certificate{}
	for _, sid := range sids {
		cert.URIs = append(cert.URIs, &url.URL{Scheme: "scope", Host: sid})
	}
	return cert
}

func testRegistry() *ScopeRegistry {
	return NewScopeRegistry([]ScopeEntry{
		{SID: "domain-sid", EngagementID: "engagement-1", Pattern: "*.example.com", ScopeType: "domain", Status: "active"},
		{SID: "exact-sid", EngagementID: "engagement-1", Pattern: "example.org", ScopeType: "domain", Status: "active"},
		{SID: "net-sid", EngagementID: "engagement-1", Pattern: "10.0.0.0/24", ScopeType: "cidr", Status: "active"},
		{SID: "ip-sid", EngagementID: "engagement-1", Pattern: "192.0.2.10", ScopeType: "ip", Status: "active"},
		{SID: "revoked-sid", EngagementID: "engagement-1", Pattern: "revoked.example", ScopeType: "domain", Status: "revoked"},
		{SID: "other-engagement", EngagementID: "engagement-2", Pattern: "10.0.0.0/24", ScopeType: "cidr", Status: "active"},
	})
}

func TestAuthorizeRequiresDomainAndResolvedIPApproval(t *testing.T) {
	authorizer := &Authorizer{
		Registry: testRegistry(),
		Resolver: fakeResolver{ips: []net.IP{net.ParseIP("10.0.0.5")}},
	}

	allowed := authorizer.Authorize(context.Background(), testCert("domain-sid", "net-sid"), "www.example.com")
	if !allowed.Allowed {
		t.Fatalf("expected allowed decision: %s", allowed.Reason)
	}
	if allowed.DialIP != "10.0.0.5" {
		t.Fatalf("unexpected dial IP %q", allowed.DialIP)
	}

	denied := authorizer.Authorize(context.Background(), testCert("domain-sid", "net-sid"), "example.com")
	if denied.Allowed {
		t.Fatal("wildcard scope must not automatically include the apex domain")
	}
}

func TestAuthorizeDeniesUnapprovedResolvedIP(t *testing.T) {
	authorizer := &Authorizer{
		Registry: testRegistry(),
		Resolver: fakeResolver{ips: []net.IP{net.ParseIP("10.0.1.5")}},
	}

	decision := authorizer.Authorize(context.Background(), testCert("domain-sid", "net-sid"), "www.example.com")
	if decision.Allowed {
		t.Fatal("expected resolved IP outside CIDR to be denied")
	}
}

func TestAuthorizeDirectIPAndRevocation(t *testing.T) {
	authorizer := &Authorizer{Registry: testRegistry(), Resolver: fakeResolver{}}

	allowed := authorizer.Authorize(context.Background(), testCert("net-sid"), "10.0.0.5")
	if !allowed.Allowed {
		t.Fatalf("expected direct in-CIDR IP to be allowed: %s", allowed.Reason)
	}

	revoked := authorizer.Authorize(context.Background(), testCert("revoked-sid"), "revoked.example")
	if revoked.Allowed {
		t.Fatal("expected revoked scope to be denied")
	}

	missingCert := authorizer.Authorize(context.Background(), nil, "10.0.0.5")
	if missingCert.Allowed {
		t.Fatal("expected missing client certificate to be denied")
	}
}

func TestAuthorizeRejectsMixedEngagementScopes(t *testing.T) {
	authorizer := &Authorizer{
		Registry: testRegistry(),
		Resolver: fakeResolver{ips: []net.IP{net.ParseIP("10.0.0.5")}},
	}

	decision := authorizer.Authorize(context.Background(), testCert("domain-sid", "other-engagement"), "www.example.com")
	if decision.Allowed {
		t.Fatal("expected scopes from different engagements to be rejected")
	}
}

func TestResolverFailureFailsClosed(t *testing.T) {
	authorizer := &Authorizer{
		Registry: testRegistry(),
		Resolver: fakeResolver{err: errors.New("resolver unavailable")},
	}

	decision := authorizer.Authorize(context.Background(), testCert("domain-sid", "net-sid"), "www.example.com")
	if decision.Allowed {
		t.Fatal("expected resolver failure to fail closed")
	}
}

func TestInvalidCIDRDoesNotMatch(t *testing.T) {
	entry := ScopeEntry{ScopeType: "cidr", Pattern: "not-a-cidr"}
	if ipMatches(entry, net.ParseIP("10.0.0.1")) {
		t.Fatal("invalid CIDR must not match")
	}
}
