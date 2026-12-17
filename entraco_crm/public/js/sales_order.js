// Entraco CRM: send the sales order confirmation by email / WhatsApp
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus === 1 && window.entraco_crm && entraco_crm.add_send_button) entraco_crm.add_send_button(frm);
	},
});
