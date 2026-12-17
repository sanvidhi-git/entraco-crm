// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Lost Order Register"] = {
	filters: [
	{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
	{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -12) },
	{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
	{ fieldname: "sales_office", label: __("Sales Office"), fieldtype: "Link", options: "Sales Office" },
	{ fieldname: "lost_reason", label: __("Reason"), fieldtype: "Link", options: "Opportunity Lost Reason" },
	{ fieldname: "competitor", label: __("Competitor"), fieldtype: "Link", options: "Competitor" },
	{ fieldname: "amount_in", label: __("Show Amounts In"), fieldtype: "Select", options: ["Base Currency (INR)", "Quoted Currency"], default: "Base Currency (INR)" },
	],
};
