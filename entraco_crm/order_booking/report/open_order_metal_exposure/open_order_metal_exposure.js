// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Open Order Metal Exposure"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "as_on_date", label: __("Metal Rate As On"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "price_basis", label: __("Price Basis"), fieldtype: "Select", options: "\nFirm\nPrice Variation (metal) Clause" },
	],
};
