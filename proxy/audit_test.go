package main

import (
	"bytes"
	"encoding/json"
	"testing"
)

func TestJSONLLoggerIncludesTargetPort(t *testing.T) {
	var output bytes.Buffer
	logger := NewJSONLLogger(&output)
	event := AuditEvent{
		TargetHost: "127.0.0.1",
		TargetIP:   "127.0.0.1",
		TargetPort: 3001,
		Decision:   "ALLOWED",
	}
	if err := logger.Log(event); err != nil {
		t.Fatalf("failed to write audit event: %v", err)
	}

	var decoded map[string]any
	if err := json.Unmarshal(output.Bytes(), &decoded); err != nil {
		t.Fatalf("invalid audit JSON: %v", err)
	}
	if decoded["target_port"] != float64(3001) {
		t.Fatalf("expected target_port 3001, got %#v", decoded["target_port"])
	}
}
