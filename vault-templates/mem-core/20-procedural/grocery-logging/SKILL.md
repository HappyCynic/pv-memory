---
name: grocery-logging
description: How to record groceries and pantry changes. Use when the user mentions buying, using up or running out of food.
metadata:
  pv_type: procedural
  version: 0.2.0
  status: proposed
---
# Grocery logging

1. Send every stock change to the pantry master named in the authority registry. Never store quantities, stock levels or expiry dates in memory.
2. Store food preferences, brands and dietary choices in memory as semantic claims, with the user's exact words.
3. If the pantry master is unavailable, say so and do not record the change elsewhere.
