/shipit:code-plan --worktree

Use slug order-total. Add an exact decimal USD string called total to the public
order response in app/api.py. Keep id and integer total_cents unchanged.
API-1: 1205 cents displays as "12.05", zero as "0.00" and -1 as "-0.01".
API-2: keep the partner and CSV formats unchanged. Update the public contract.
