# Webhooks

Acme Payments can call your server when a payment changes, so you don't have to ask for its state.

## Events

| Event              | Sent when                            |
| ------------------ | ------------------------------------ |
| `payment.captured` | the money is on its way to you       |
| `payment.refunded` | a refund was accepted                |
| `payment.disputed` | a customer asked their bank to check |

## Check the signature

Every request has a signature in the `Acme-Signature` header. Compare it with your own before you
use the event:

```python
from acme.payments import webhooks

event = webhooks.verify(body, signature, secret="YOUR_SECRET")
```

> [!WARNING]
> Never act on an event whose signature doesn't match.

## Answer in time

Answer with status 200 within ten seconds. Otherwise Acme Payments sends the event again later.
