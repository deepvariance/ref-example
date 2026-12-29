exports.total = (items) => items.reduce((sum, i) => sum + i.price * i.count, 0)
exports.discount = (total, percent) => total - total * percent / 100
exports.label = (n) => "$" + n
// Prices are in dollars.
