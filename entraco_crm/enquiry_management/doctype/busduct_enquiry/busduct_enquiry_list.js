frappe.listview_settings["Busduct Enquiry"] = {
	add_fields: ["status", "customer_name", "project_name", "submission_due_date"],
	get_indicator(doc) {
		const colors = {
			Open: "orange", "Under Technical Clearance": "yellow", "Technically Cleared": "cyan", Quoted: "blue",
			"PO Received": "purple", "Order Received": "green", Lost: "red", "On Hold": "gray", Regretted: "gray", Cancelled: "gray",
		};
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
