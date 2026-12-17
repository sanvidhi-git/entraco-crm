// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Marketing Plan vs Achievement"] = {
	filters: [
	{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
	{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -12) },
	{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
	{ fieldname: "sales_office", label: __("Sales Office"), fieldtype: "Link", options: "Sales Office" },
	{ fieldname: "date_based_on", label: __("Period Based On"), fieldtype: "Select", options: "Enquiry Date\nExpected Finalisation", default: "Enquiry Date" },
	{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nOpen\nUnder Technical Clearance\nTechnically Cleared\nQuoted\nPO Received\nOrder Received\nLost\nOn Hold\nRegretted\nCancelled" },
	{ fieldname: "enquiry_owner", label: __("Marketing Executive"), fieldtype: "Link", options: "User" },
	{ fieldname: "amount_in", label: __("Show Amounts In"), fieldtype: "Select", options: ["Base Currency (INR)", "Quoted Currency"], default: "Base Currency (INR)" },
	],
};
