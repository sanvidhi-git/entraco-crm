// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Price Variation Statement"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "from_date", label: __("Dispatched From"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -1) },
		{ fieldname: "to_date", label: __("Dispatched To"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "sales_order", label: __("Sales Order"), fieldtype: "Link", options: "Sales Order" },
		{ fieldname: "pv_formula", label: __("PV Formula"), fieldtype: "Link", options: "PV Formula" },
		{ fieldname: "price_index", label: __("Index"), fieldtype: "Link", options: "Price Index" },
		{ fieldname: "reference_date", label: __("Reference Date (blank = dispatch date)"), fieldtype: "Date" },
		{ fieldname: "amount_in", label: __("Show Amounts In"), fieldtype: "Select", options: ["Base Currency (INR)", "Quoted Currency"], default: "Base Currency (INR)" },
	],
};
