// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Order Acknowledgement", {
	setup(frm) {
		frm.set_query("quotation", () => ({
			filters: Object.assign({ docstatus: 1 }, frm.doc.busduct_enquiry ? { busduct_enquiry: frm.doc.busduct_enquiry } : {}),
		}));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && window.entraco_crm && entraco_crm.add_send_button) entraco_crm.add_send_button(frm);
		if (frm.doc.docstatus === 1 && !frm.doc.sales_order) {
			frm.add_custom_button(__("Sales Order"), () => {
				frappe.call({
					method: "entraco_crm.order_booking.api.make_sales_order",
					args: { order_acknowledgement: frm.doc.name },
					freeze: true,
					callback: (r) => r.message && frappe.set_route("Form", "Sales Order", r.message),
				});
			}, __("Create"));
			frm.page.set_inner_btn_group_as_primary(__("Create"));
		}
		if (frm.doc.docstatus === 0 && !frm.is_new()) {
			const pending = ["technical_review", "commercial_review", "payment_terms_review", "delivery_review"].filter((f) => !frm.doc[f]);
			if (pending.length) {
				frm.dashboard.set_headline_alert(__("Order review: {0} of 4 points pending. Tick them on the Order Review tab before approval.", [pending.length]), "orange");
			}
		}
	},
	quotation(frm) {
		if (!frm.doc.quotation) return;
		frappe.db.get_value("Quotation", frm.doc.quotation, ["party_name", "busduct_enquiry", "net_total"]).then((r) => {
			const q = r.message || {};
			if (q.party_name) frm.set_value("customer", q.party_name);
			if (q.busduct_enquiry && !frm.doc.busduct_enquiry) frm.set_value("busduct_enquiry", q.busduct_enquiry);
			if (!frm.doc.po_value) frm.set_value("po_value", q.net_total);
		});
	},
});
