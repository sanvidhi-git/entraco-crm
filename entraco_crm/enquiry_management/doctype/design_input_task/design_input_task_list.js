frappe.listview_settings["Design Input Task"] = {
	add_fields: ["status", "required_by"],
	get_indicator(doc) {
		if (["Open", "In Progress", "Awaiting Client Input"].includes(doc.status) && doc.required_by
			&& doc.required_by < frappe.datetime.get_today()) {
			return [__("Overdue"), "red", "status,in,Open|In Progress|Awaiting Client Input"];
		}
		const colors = { Open: "orange", "In Progress": "blue", "Awaiting Client Input": "yellow", Completed: "green", Cancelled: "gray" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
