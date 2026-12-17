// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Design Input Task", {
	setup(frm) {
		frm.set_query("assigned_to", () => ({ query: "frappe.core.doctype.user.user.user_query", filters: { ignore_user_type: 0 } }));
	},
	refresh(frm) {
		const colors = { Open: "orange", "In Progress": "blue", "Awaiting Client Input": "yellow", Completed: "green", Cancelled: "gray" };
		frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "gray");
		if (frm.is_new()) return;
		if (["Open", "Awaiting Client Input"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Start"), () => { frm.set_value("status", "In Progress"); frm.save(); }, __("Status"));
		}
		if (["Open", "In Progress", "Awaiting Client Input"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Awaiting Client Input"), () => { frm.set_value("status", "Awaiting Client Input"); frm.save(); }, __("Status"));
			frm.add_custom_button(__("Complete"), () => {
				frappe.prompt([
					{ fieldname: "result", fieldtype: "Select", label: __("Result"), reqd: 1,
						options: ["Cleared", "Cleared with Deviations", "Not Feasible", "Input Provided"],
						default: frm.doc.task_type === "Technical Clearance" ? "Cleared" : "Input Provided" },
					{ fieldname: "design_remarks", fieldtype: "Small Text", label: __("Remarks") },
				], (v) => {
					frm.set_value({ result: v.result, design_remarks: v.design_remarks || frm.doc.design_remarks, status: "Completed" });
					frm.save();
				}, __("Complete Design Task"), __("Complete"));
			}, __("Status"));
		}
		if (window.entraco_crm && entraco_crm.add_send_button) entraco_crm.add_send_button(frm);
	},
});
