// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["PO Register"] = {
	filters: [
	{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
	{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -12) },
	{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
	{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
	{ fieldname: "only_enquiry_orders", label: __("Only Orders from Busduct Enquiries"), fieldtype: "Check", default: 0 },
	{ fieldname: "amount_in", label: __("Show Amounts In"), fieldtype: "Select", options: ["Base Currency (INR)", "Quoted Currency"], default: "Base Currency (INR)" },
	],
};
