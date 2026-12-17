// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Purchase Index Variance"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_months(frappe.datetime.get_today(), -1) },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "document_type", label: __("Document"), fieldtype: "Select", options: "Purchase Invoice\nPurchase Receipt\nPurchase Order", default: "Purchase Invoice" },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
		{ fieldname: "price_index", label: __("Price Index"), fieldtype: "Link", options: "Price Index",
			get_query: () => ({ filters: { index_type: "Material Rate" } }) },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Document Line\nMaterial\nSupplier", default: "Document Line" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (["variance", "variance_pct"].includes(column.fieldname) && data && data[column.fieldname] > 0) {
			value = `<span style="color: var(--red-600)">${value}</span>`;
		}
		return value;
	},
};
