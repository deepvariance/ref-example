const test = require("node:test"), assert = require("node:assert"), c = require("./cart")
test("adds up the cart", () => assert.equal(c.total([{ price: 5, count: 2 }, { price: 1, count: 3 }]), 13))
test("takes off a discount", () => assert.equal(c.discount(200, 10), 180))
test("shows cents", () => assert.equal(c.label(5), "$5.00"))
