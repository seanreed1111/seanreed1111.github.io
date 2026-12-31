# Refund rules

The rules of the invented shop in this example. The code and its tests both have to follow this page.

1. **Damaged goods:** the full price back, however long ago they were delivered.
2. **Up to and including day 30 after delivery:** the full price back.
3. **From day 31 up to and including day 60:** half the price back, rounded down to a whole cent.
4. **After day 60:** nothing.
5. **Coupons:** never more than the customer paid.
6. **Who decides:** the AI assistant pays refunds of up to and including $50.00 by itself. Above that, a person decides.
