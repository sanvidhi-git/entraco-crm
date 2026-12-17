// Entraco CRM: Send by Email / WhatsApp from a CRM record (CRM Message Template)
window.entraco_crm = window.entraco_crm || {};

entraco_crm.add_send_button = function (frm) {
	if (frm.is_new() || frm.doc.docstatus === 2) return;
	frm.add_custom_button(__("Send by Email / WhatsApp"), () => entraco_crm.send_dialog(frm));
};

entraco_crm.send_dialog = function (frm, template) {
	const M = "entraco_crm.messaging";
	frappe.call({ method: `${M}.get_message`, args: { doctype: frm.doctype, name: frm.docname, template } }).then((r) => {
		const m = r.message || {};
		const both = m.channel === "Email and WhatsApp";
		const d = new frappe.ui.Dialog({
			title: __("Send {0}", [frm.docname]),
			size: "large",
			fields: [
				{ fieldname: "template", fieldtype: "Select", label: __("Template"), options: [""].concat(m.templates || []), default: m.template,
					onchange() {
						const t = d.get_value("template");
						if (t && t !== m.template) { d.hide(); entraco_crm.send_dialog(frm, t); }
					} },
				{ fieldtype: "Column Break" },
				{ fieldname: "email", fieldtype: "Check", label: __("Email"), default: both || m.channel === "Email" ? 1 : 0 },
				{ fieldname: "whatsapp", fieldtype: "Check", label: __("WhatsApp"), default: both || m.channel === "WhatsApp" ? 1 : 0,
					description: m.whatsapp_channel === "Frappe WhatsApp App" ? __("Sent through the WhatsApp app")
						: __("Opens WhatsApp with the message filled in") },
				{ fieldtype: "Section Break" },
				{ fieldname: "recipients_email", fieldtype: "Data", options: "Email", label: __("To (email)"), default: m.email },
				{ fieldtype: "Column Break" },
				{ fieldname: "mobile", fieldtype: "Data", label: __("WhatsApp Number"), default: m.mobile,
					description: __("Country code {0} is added to a 10-digit number", ["+91"]) },
				{ fieldtype: "Section Break" },
				{ fieldname: "subject", fieldtype: "Data", label: __("Subject (email)"), default: m.subject, depends_on: "email" },
				{ fieldname: "message", fieldtype: "Small Text", label: __("Message"), default: m.message, reqd: 1 },
				{ fieldname: "attach_print", fieldtype: "Check", label: __("Attach PDF to email"), default: m.attach_print ? 1 : 0,
					depends_on: "email" },
				{ fieldname: "print_format", fieldtype: "Link", options: "Print Format", label: __("Print Format"), default: m.print_format,
					depends_on: "eval:doc.email && doc.attach_print" },
			],
			primary_action_label: __("Send"),
			primary_action(v) {
				if (!v.email && !v.whatsapp) { frappe.msgprint(__("Tick Email or WhatsApp")); return; }
				// open the WhatsApp tab now, inside the click, so the browser does not block it
				const wa = v.whatsapp && m.whatsapp_channel !== "Frappe WhatsApp App" ? window.open("", "_blank") : null;
				frappe.call({
					method: `${M}.send`,
					args: Object.assign({ doctype: frm.doctype, name: frm.docname, template: v.template }, v),
					freeze: true,
					callback(res) {
						const out = res.message || {};
						if (wa && out.whatsapp_url) wa.location = out.whatsapp_url; else if (wa) wa.close();
						const sent = [];
						if (out.email) sent.push(__("email queued"));
						if (out.whatsapp === "sent") sent.push(__("WhatsApp sent"));
						if (out.whatsapp === "link") sent.push(__("WhatsApp opened"));
						frappe.show_alert({ message: sent.join(", "), indicator: "green" });
						d.hide();
						frm.reload_doc();
					},
					error() { if (wa) wa.close(); },
				});
			},
		});
		d.show();
	});
};
