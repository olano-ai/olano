# Control Zero guard

An optional check that runs before every tool call, for every agent. It reads
the call, compares it with a policy file you keep, and either lets it run or
blocks it. Every decision is written to an audit log.

It is off by default and does nothing until you switch it on.

## What the starter policy does

`deploy/controlzero/controlzero.yaml` ships with these rules:

| Action | Rule |
|---|---|
| Stripe and PayPal refunds | Allowed only for a set amount up to $50. A full refund (amount `0` or blank), an amount that isn't a plain number, or another currency is blocked. |
| Any other tool with `refund` in its name | Blocked until you add a rule for it. |
| `drive_share` | Allowed only with a named email address. A link anyone can open is blocked. |
| `drive_delete` | Moving to Trash is allowed; `permanent: true` is blocked. |
| `sheets_delete_sheet`, `airtable_delete_record` | Blocked. |
| Everything else | Runs as normal. |

Refunds are checked twice. The guard works out whether the amount is safe, and
the policy checks the raw amount again on its own, so a mistake in one layer is
caught by the other.

## Switch it on

1. Install the extra: `uv add "olano[controlzero]"`.
2. Copy `deploy/controlzero/controlzero.yaml` somewhere outside any agent
   workspace, so agents cannot edit it, and change it if you need to.
3. In the agent's `config.yaml`:

```yaml
security:
  controlzero_enabled: true
  controlzero_policy_file: /etc/olano/controlzero.yaml
  controlzero_mode: watch        # watch | enforce
  controlzero_refund_cap: 50     # keep in step with the policy file
  controlzero_refund_currency: USD
```

No Control Zero account or API key is needed; the policy file is read locally.

The policy file is read once, when the agent starts. Restart the agent after
editing it; until then the running agents keep the rules they started with.

## Watch first, then enforce

In `watch` mode nothing is blocked. Each call the policy would block is logged
as `Control Zero would block …`, so you can see what enforcing would change.
Run it for about a week, adjust the policy, then set `controlzero_mode:
enforce`.

## When something goes wrong

The guard fails closed. In both modes, if the policy file is missing or broken,
the Control Zero package is not installed, or the check itself errors, the tool
call is blocked and the error is logged. A broken policy file therefore stops
every tool call, including harmless ones, until it is fixed.

The guard runs after all other middleware hooks, so no hook can change a call
after the guard approved it.

## The audit log

Decisions are written as JSON lines to `controlzero.log` in the working
directory, rotated daily and kept for 30 days. Each line holds the tool, the
decision, the rule that matched and a hash of the arguments, not the argument
values themselves.

Do not set `LOGURU_LEVEL` above `INFO` on a deployment that uses the guard:
the audit log is written at `INFO`, and a higher level stops it being written
while blocking carries on.

## The refund cap and currencies

Stripe refunds are counted in the smallest unit of the charge's currency, so
the cap of 5000 is $50.00 for a dollar charge but ¥5,000 for a yen charge.
PayPal refunds are only allowed in `controlzero_refund_currency`.
