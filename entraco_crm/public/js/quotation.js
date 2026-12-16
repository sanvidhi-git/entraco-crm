// Entraco CRM: quotation made from a Busduct Enquiry (format F-Sales-02)
frappe.ui.form.on("Quotation", {
	setup(frm) {
		frm.set_query("busduct_enquiry", () => ({
			filters: Object.assign(
				{ status: ["not in", ["Lost", "Cancelled", "Regretted", "Order Received"]] },
				frm.doc.quotation_to === "Customer" && frm.doc.party_name ? { customer: frm.doc.party_name } : {}
			),
		}));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.busduct_enquiry && ["Open", "Replied", "Partially Ordered"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Order Acknowledgement (PO received)"), () => {
				frappe.set_route("Form", "Busduct Enquiry", frm.doc.busduct_enquiry);
				frappe.show_alert(__("Use Create > Order Acknowledgement on the enquiry"));
			}, __("Create"));
		}
	},
});
