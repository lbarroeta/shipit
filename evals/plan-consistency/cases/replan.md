Refresh the order-total plan using slug order-total. Add the decimal USD total
to the public order response while keeping id and total_cents.
API-1: 1205 cents becomes "12.05". Keep the partner and CSV payloads unchanged.
API-2 (new): also cover zero as "0.00". Update the public contract.
