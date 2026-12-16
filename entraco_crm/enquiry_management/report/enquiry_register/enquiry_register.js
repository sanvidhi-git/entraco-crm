// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Enquiry Register"] = {
	filters: [
	{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
	{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -12) },
	{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
	{ fieldname: "sales_office", label: __("Sales Office"), fieldtype: "Link", options: "Sales Office" },
	{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nOpen\nUnder Technical Clearance\nTechnically Cleared\nQuoted\nPO Received\nOrder Received\nLost\nOn Hold\nRegretted\nCancelled" },
	{ fieldname: "sector", label: __("Sector"), fieldtype: "Link", options: "Market Sector" },
	{ fieldname: "busduct_project", label: __("Project"), fieldtype: "Link", options: "Busduct Project" },
	{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
	{ fieldname: "consultant", label: __("Consultant"), fieldtype: "Link", options: "Consultant" },
	{ fieldname: "enquiry_owner", label: __("Marketing Executive"), fieldtype: "Link", options: "User" },
	],
};
