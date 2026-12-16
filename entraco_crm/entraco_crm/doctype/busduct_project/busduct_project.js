// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Busduct Project", {
	refresh(frm) {
		const rows = (frm.doc.__onload || {}).enquiries || [];
		const field = frm.get_field("enquiries_html");
		if (frm.is_new()) {
			field.$wrapper.html("");
			return;
		}
		frm.add_custom_button(__("New Enquiry for this Project"), () => {
			frappe.new_doc("Busduct Enquiry", {
				busduct_project: frm.doc.name,
				sector: frm.doc.sector,
				consultant: frm.doc.consultant,
			});
		});
		frm.add_custom_button(__("Project Enquiry Summary"), () => {
			frappe.set_route("query-report", "Project Enquiry Summary", { busduct_project: frm.doc.name });
		});
		if (!rows.length) {
			field.$wrapper.html(`<div class="text-muted small">${__("No enquiry yet.")}</div>`);
			return;
		}
		const won = rows.find((r) => r.status === "Order Received");
		const body = rows.map((r) => `<tr>
			<td><a href="${frappe.utils.get_form_link("Busduct Enquiry", r.name)}">${frappe.utils.escape_html(r.name)}</a></td>
			<td>${frappe.datetime.str_to_user(r.enquiry_date) || ""}</td>
			<td>${frappe.utils.escape_html(r.customer_name || "")}</td>
			<td>${frappe.utils.escape_html(r.party_type || "")}</td>
			<td>${frappe.utils.escape_html(r.sales_office || "")}</td>
			<td>${r.quotation ? frappe.utils.escape_html(r.quotation) : ""}</td>
			<td>${__(r.status)}</td>
			<td class="text-right">${r.offer_value_inr ? format_currency(r.offer_value_inr, "INR") : ""}</td>
		</tr>`).join("");
		field.$wrapper.html(`
			<div class="small mb-2">${__("{0} enquiries", [rows.length])}${won ? " &middot; <b>" + __("Order received from {0}", [frappe.utils.escape_html(won.customer_name)]) + "</b>" : ""}</div>
			<table class="table table-bordered table-sm small">
				<thead><tr><th>${__("Enquiry")}</th><th>${__("Date")}</th><th>${__("Enquirer")}</th><th>${__("Type")}</th>
				<th>${__("Office")}</th><th>${__("Quotation")}</th><th>${__("Status")}</th><th class="text-right">${__("Offer (INR)")}</th></tr></thead>
				<tbody>${body}</tbody>
			</table>`);
	},
});
