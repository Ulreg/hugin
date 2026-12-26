package main

import (
	"crypto/x509"
	"errors"
	"net"
	"strings"
	"sync"
)

const activeStatus = "active"

type ScopeEntry struct {
	SID          string `json:"sid"`
	EngagementID string `json:"engagement_id"`
	Pattern      string `json:"pattern"`
	ScopeType    string `json:"scope_type"`
	Port         int    `json:"port,omitempty"`
	Status       string `json:"status"`
}

func portMatches(entry ScopeEntry, port int) bool {
	return entry.Port == port
}

func entriesForPort(entries []ScopeEntry, port int) []ScopeEntry {
	matching := make([]ScopeEntry, 0, len(entries))
	for _, entry := range entries {
		if portMatches(entry, port) {
			matching = append(matching, entry)
		}
	}
	return matching
}

type ScopeRegistry struct {
	mu      sync.RWMutex
	entries map[string]ScopeEntry
}

func NewScopeRegistry(entries []ScopeEntry) *ScopeRegistry {
	r := &ScopeRegistry{entries: make(map[string]ScopeEntry)}
	r.Replace(entries)
	return r
}

func (r *ScopeRegistry) Replace(entries []ScopeEntry) {
	next := make(map[string]ScopeEntry, len(entries))
	for _, entry := range entries {
		next[entry.SID] = entry
	}
	r.mu.Lock()
	r.entries = next
	r.mu.Unlock()
}

func (r *ScopeRegistry) activeForSIDs(sids []string) ([]ScopeEntry, error) {
	if len(sids) == 0 {
		return nil, errors.New("certificate contains no scope identifiers")
	}

	r.mu.RLock()
	defer r.mu.RUnlock()

	entries := make([]ScopeEntry, 0, len(sids))
	engagementID := ""
	for _, sid := range sids {
		entry, ok := r.entries[sid]
		if !ok || entry.Status != activeStatus {
			return nil, errors.New("scope is revoked, inactive, or unknown")
		}
		if entry.Port < 1 || entry.Port > 65535 {
			return nil, errors.New("scope has invalid or missing port")
		}
		if engagementID == "" {
			engagementID = entry.EngagementID
		} else if entry.EngagementID != engagementID {
			return nil, errors.New("certificate scopes belong to different engagements")
		}
		entries = append(entries, entry)
	}
	return entries, nil
}

func normalizeHost(host string) string {
	return strings.ToLower(strings.TrimSuffix(strings.TrimSpace(host), "."))
}

func domainMatches(pattern, host string) bool {
	pattern = normalizeHost(pattern)
	host = normalizeHost(host)
	if pattern == "" || host == "" {
		return false
	}
	if strings.HasPrefix(pattern, "*.") {
		suffix := pattern[1:]
		return len(host) > len(suffix) && strings.HasSuffix(host, suffix)
	}
	return host == pattern
}

func ipMatches(entry ScopeEntry, ip net.IP) bool {
	switch entry.ScopeType {
	case "ip":
		expected := net.ParseIP(entry.Pattern)
		return expected != nil && expected.Equal(ip)
	case "cidr":
		_, network, err := net.ParseCIDR(entry.Pattern)
		return err == nil && network.Contains(ip)
	default:
		return false
	}
}

func scopeSIDsFromCert(cert *x509.Certificate) ([]string, error) {
	if cert == nil {
		return nil, errors.New("missing peer certificate")
	}

	var sids []string
	seen := make(map[string]struct{})
	add := func(sid string) {
		if sid != "" {
			if _, ok := seen[sid]; !ok {
				seen[sid] = struct{}{}
				sids = append(sids, sid)
			}
		}
	}

	for _, uri := range cert.URIs {
		if uri.Scheme == "scope" {
			add(uri.Host)
		}
	}
	for _, name := range cert.DNSNames {
		if strings.HasPrefix(name, "SID-") {
			add(strings.TrimPrefix(name, "SID-"))
		}
	}
	if len(sids) == 0 {
		return nil, errors.New("certificate contains no scope identifiers")
	}
	return sids, nil
}
