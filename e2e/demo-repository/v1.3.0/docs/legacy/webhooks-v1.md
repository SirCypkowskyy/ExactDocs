# Webhooks v1

Acme Payments stopped sending v1 events in January 2025. The current events are in
`docs/guide/webhooks.md`.

## Events

| Event       | Sent when               |
| ----------- | ----------------------- |
| `charge.ok` | a charge went through   |
| `charge.no` | a charge didn't         |

## Signature

Each v1 request had an MD5 checksum of its body in the `X-Acme-Sum` header.
