export function exportOrders(orders) {
	return orders.map((order) => JSON.stringify({ id: order.id, amount: order.amount.toFixed(2) })).join("\n");
}
