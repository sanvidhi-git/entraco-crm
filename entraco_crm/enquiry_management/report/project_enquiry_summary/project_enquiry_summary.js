// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Project Enquiry Summary"] = {
	filters: [
		{ fieldname: "busduct_project", label: __("Project"), fieldtype: "Link", options: "Busduct Project" },
		{ fieldname: "from_date", label: __("Enquiries From"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -24) },
		{ fieldname: "to_date", label: __("Enquiries To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "sector", label: __("Sector"), fieldtype: "Link", options: "Market Sector" },
		{ fieldname: "consultant", label: __("Consultant"), fieldtype: "Link", options: "Consultant" },
		{ fieldname: "only_multiple", label: __("Only Projects with 2+ Enquirers"), fieldtype: "Check", default: 0 },
	{ fieldname: "amount_in", label: __("Show Amounts In"), fieldtype: "Select", options: ["Base Currency (INR)", "Quoted Currency"], default: "Base Currency (INR)" },
	],
	tree: true,
	name_field: "name",
	parent_field: "parent_project",
	initial_depth: 1,
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.indent === 0) value = `<b>${value}</b>`;
		return value;
	},
};
