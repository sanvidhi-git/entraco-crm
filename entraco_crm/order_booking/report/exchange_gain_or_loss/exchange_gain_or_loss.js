// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Exchange Gain or Loss"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "as_on_date", label: __("Re-value Open Amounts as on"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "from_date", label: __("Enquiries From"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -12) },
		{ fieldname: "to_date", label: __("Enquiries To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "currency", label: __("Currency"), fieldtype: "Link", options: "Currency" },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "busduct_project", label: __("Project"), fieldtype: "Link", options: "Busduct Project" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && column.fieldname && (column.fieldname.startsWith("gain_") || ["realised_on_payment", "unrealised", "total"].includes(column.fieldname))) {
			const v = data[column.fieldname] || 0;
			if (v < 0) value = `<span style="color:var(--red-600)">${value}</span>`;
			else if (v > 0) value = `<span style="color:var(--green-600)">${value}</span>`;
		}
		return value;
	},
};
