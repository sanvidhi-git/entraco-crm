// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Price Variation Statement"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "from_date", label: __("Dispatched From"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -1) },
		{ fieldname: "to_date", label: __("Dispatched To"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "sales_order", label: __("Sales Order"), fieldtype: "Link", options: "Sales Order" },
		{ fieldname: "material", label: __("Material"), fieldtype: "Link", options: "Price Index Material" },
		{ fieldname: "reference_date", label: __("Reference Date (blank = dispatch date)"), fieldtype: "Date" },
		{ fieldname: "include_firm_orders", label: __("Include Firm-price Orders"), fieldtype: "Check", default: 0 },
	],
};
