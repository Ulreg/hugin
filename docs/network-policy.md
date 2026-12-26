# Network policy

The safety boundary is the network, not the agent prompt.

## Required invariants

1. Task containers have no direct default route or external firewall bypass.
2. All task egress uses the ScopeSentry proxy through a dedicated network namespace or equivalent enforced routing.
3. The proxy resolves DNS and selects the dial address; task containers cannot supply a different resolved IP.
4. The proxy requires a CA-signed client certificate with scope URI SANs and authorizes the exact destination IP and TCP port.
5. Scope entries without an explicit port are denied; approval challenges are bound to the port.
6. Every allow or deny decision is written to the audit log with `target_port`.
7. The proxy listens on loopback or a private interface by default and is never exposed publicly.

## Deployment checklist

- Create an isolated network namespace for task containers.
- Provide only a route toward the proxy namespace.
- Block direct outbound traffic from the task namespace.
- Store the CA private key encrypted at rest and outside task containers.
- Rotate worker certificates after each task or after 60 minutes, whichever comes first.
- Review `audit.jsonl` and the PostgreSQL `audit_logs` table regularly.
