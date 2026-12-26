package main

import (
	"encoding/json"
	"io"
	"sync"
	"time"
)

type AuditEvent struct {
	Timestamp      time.Time `json:"timestamp"`
	Action         string    `json:"action"`
	SourceWorkerID string    `json:"source_worker_id,omitempty"`
	TargetHost     string    `json:"target_host,omitempty"`
	TargetIP       string    `json:"target_ip,omitempty"`
	TargetPort     int       `json:"target_port,omitempty"`
	MatchedSID     string    `json:"matched_sid,omitempty"`
	Decision       string    `json:"decision"`
	Reason         string    `json:"reason,omitempty"`
	CertSerial     string    `json:"cert_serial,omitempty"`
}

type AuditLogger interface {
	Log(event AuditEvent) error
}

type JSONLLogger struct {
	mu sync.Mutex
	w  io.Writer
}

func NewJSONLLogger(w io.Writer) *JSONLLogger {
	return &JSONLLogger{w: w}
}

func (l *JSONLLogger) Log(event AuditEvent) error {
	if event.Timestamp.IsZero() {
		event.Timestamp = time.Now().UTC()
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	return json.NewEncoder(l.w).Encode(event)
}
