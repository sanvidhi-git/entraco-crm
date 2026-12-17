// Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
// For license information, please see license.txt

const ENQ_OPEN = ["Open", "Under Technical Clearance", "Technically Cleared", "Quoted", "PO Received", "On Hold"];

frappe.ui.form.on("Busduct Enquiry", {
	setup(frm) {
		frm.set_query("busduct_project", () => ({}));
		frm.set_query("item_code", "items", () => ({ filters: { disabled: 0, is_sales_item: 1 } }));
		frm.set_query("product_type", "items", () => ({ filters: { enabled: 1 } }));
		frm.set_query("bom", "items", () => ({ filters: { is_active: 1, docstatus: 1 } }));
		frm.set_query("quotation", () => ({ filters: { busduct_enquiry: frm.doc.name } }));
	},

	refresh(frm) {
		render_related(frm, (frm.doc.__onload || {}).related || []);
		render_design_tasks(frm, (frm.doc.__onload || {}).design_tasks || []);
		if (frm.is_new()) return;
		const open = ENQ_OPEN.includes(frm.doc.status);
		set_indicator(frm);

		if (open && !frm.doc.forwarded_on && frm.doc.clearance_required) {
			frm.add_custom_button(__("Forward for Technical Clearance"), () => forward_dialog(frm), __("Actions"));
		}
		if (open && frm.doc.forwarded_on && !frm.doc.cleared_on) {
			frm.add_custom_button(__("Mark Technically Cleared"), () => clear_dialog(frm), __("Actions"));
		}
		if (open) {
			frm.add_custom_button(__("Add Follow-up"), () => follow_up_dialog(frm), __("Actions"));
		}
		if (open && !frm.doc.sales_order) {
			frm.add_custom_button(__("Mark Lost"), () => lost_dialog(frm), __("Actions"));
		}
		if (["Lost", "On Hold", "Regretted", "Cancelled"].includes(frm.doc.status) && frappe.user.has_role(["Sales Manager", "System Manager"])) {
			frm.add_custom_button(__("Reopen"), () => frm.call("reopen").then(() => frm.reload_doc()), __("Actions"));
		}

		if (!frm.doc.customer && open) {
			frm.add_custom_button(__("Customer"), () => {
				frappe.call({
					method: "entraco_crm.enquiry_management.api.create_customer",
					args: { enquiry: frm.doc.name },
					freeze: true,
					callback: (r) => {
						frappe.show_alert({ message: __("Customer {0} created", [r.message]), indicator: "green" });
						frm.reload_doc();
					},
				});
			}, __("Create"));
		}
		if (open) {
			frm.add_custom_button(__("Design Input Task"), () => design_task_dialog(frm), __("Create"));
		}
		if (window.entraco_crm && entraco_crm.add_send_button) entraco_crm.add_send_button(frm);
		if (open) {
			frm.add_custom_button(__("Data Sheet"), () => make_and_open(frm,
				"entraco_crm.enquiry_management.api.make_data_sheet", "Busduct Data Sheet"), __("Create"));
			if (!["PO Received"].includes(frm.doc.status)) {
				frm.add_custom_button(__("Quotation"), () => {
					if (!frm.doc.customer) {
						frappe.msgprint(__("Create the customer first (Create > Customer) or select an existing customer."));
						return;
					}
					make_and_open(frm, "entraco_crm.enquiry_management.api.make_quotation", "Quotation");
				}, __("Create"));
			}
		}
		if (frm.doc.quotation && !frm.doc.order_acknowledgement && open) {
			frm.add_custom_button(__("Order Acknowledgement (PO received)"), () => po_dialog(frm), __("Create"));
		}
		if (frm.doc.order_acknowledgement && !frm.doc.sales_order) {
			frm.add_custom_button(__("Sales Order"), () => {
				frappe.db.get_value("Order Acknowledgement", frm.doc.order_acknowledgement, "docstatus").then((r) => {
					if (r.message.docstatus !== 1) {
						frappe.msgprint(__("Approve Order Acknowledgement {0} first", [frm.doc.order_acknowledgement]));
						frappe.set_route("Form", "Order Acknowledgement", frm.doc.order_acknowledgement);
						return;
					}
					frappe.call({
						method: "entraco_crm.order_booking.api.make_sales_order",
						args: { order_acknowledgement: frm.doc.order_acknowledgement },
						freeze: true,
						callback: (r) => frappe.set_route("Form", "Sales Order", r.message),
					});
				});
			}, __("Create"));
		}
	},

	busduct_project(frm) {
		if (!frm.doc.busduct_project) return render_related(frm, []);
		frappe.call({
			method: "entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry.get_project_enquiries",
			args: { busduct_project: frm.doc.busduct_project, exclude: frm.doc.name },
			callback: (r) => render_related(frm, r.message || []),
		});
		frappe.db.get_value("Busduct Project", frm.doc.busduct_project, "sector").then((r) => {
			if (r.message && r.message.sector && !frm.doc.sector) frm.set_value("sector", r.message.sector);
		});
	},

	customer(frm) {
		if (!frm.doc.customer) return;
		frappe.db.get_value("Customer", frm.doc.customer, ["customer_name", "busduct_party_type"]).then((r) => {
			const c = r.message || {};
			if (c.customer_name) frm.set_value("customer_name", c.customer_name);
			if (c.busduct_party_type) frm.set_value("party_type", c.busduct_party_type);
		});
	},

	currency(frm) {
		if (frm.doc.currency === "INR") frm.set_value("conversion_rate", 1);
	},
});

frappe.ui.form.on("Busduct Enquiry Item", {
	quantity: (frm, cdt, cdn) => set_amount(frm, cdt, cdn),
	estimated_rate: (frm, cdt, cdn) => set_amount(frm, cdt, cdn),
});

function set_amount(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "estimated_amount", flt(row.quantity) * flt(row.estimated_rate));
}

function set_indicator(frm) {
	const colors = {
		Open: "orange", "Under Technical Clearance": "yellow", "Technically Cleared": "cyan", Quoted: "blue",
		"PO Received": "purple", "Order Received": "green", Lost: "red", "On Hold": "gray", Regretted: "gray", Cancelled: "gray",
	};
	frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "gray");
}

function render_related(frm, rows) {
	const field = frm.get_field("related_enquiries_html");
	if (!field) return;
	if (!frm.doc.busduct_project) {
		field.$wrapper.html("");
		return;
	}
	if (!rows.length) {
		field.$wrapper.html(`<div class="text-muted small">${__("No other enquiry is registered for this project yet.")}</div>`);
		return;
	}
	const body = rows.map((r) => `<tr>
		<td><a href="${frappe.utils.get_form_link("Busduct Enquiry", r.name)}">${frappe.utils.escape_html(r.name)}</a></td>
		<td>${frappe.datetime.str_to_user(r.enquiry_date) || ""}</td>
		<td>${frappe.utils.escape_html(r.customer_name || "")}</td>
		<td>${frappe.utils.escape_html(r.party_type || "")}</td>
		<td>${frappe.utils.escape_html(r.sales_office || "")}</td>
		<td>${__(r.status)}</td>
		<td class="text-right">${r.offer_value_inr ? format_currency(r.offer_value_inr, "INR") : ""}</td>
	</tr>`).join("");
	field.$wrapper.html(`
		<div class="small text-muted mb-1">${__("{0} other enquiries for this project (contractors / OEMs quoting the same client project)", [rows.length])}</div>
		<table class="table table-bordered table-sm small">
			<thead><tr><th>${__("Enquiry")}</th><th>${__("Date")}</th><th>${__("Enquirer")}</th><th>${__("Type")}</th>
			<th>${__("Office")}</th><th>${__("Status")}</th><th class="text-right">${__("Offer (INR)")}</th></tr></thead>
			<tbody>${body}</tbody>
		</table>`);
}

function make_and_open(frm, method, doctype) {
	frappe.call({
		method,
		args: { enquiry: frm.doc.name },
		freeze: true,
		callback: (r) => r.message && frappe.set_route("Form", doctype, r.message),
	});
}

function forward_dialog(frm) {
	frappe.db.get_single_value("Entraco CRM Settings", "default_clearance_user").then((user) => {
		const d = new frappe.ui.Dialog({
			title: __("Forward for Technical Clearance"),
			fields: [
				{ fieldname: "user", fieldtype: "Link", options: "User", label: __("Design Engineer"), reqd: 1,
					default: frm.doc.forward_to || user },
				{ fieldname: "required_by", fieldtype: "Date", label: __("Required By"),
					description: __("Blank: today + the days in Entraco CRM Settings, not later than the offer due date") },
				{ fieldname: "note", fieldtype: "Small Text", label: __("Note to design") },
			],
			primary_action_label: __("Forward"),
			primary_action(values) {
				d.hide();
				frm.call("forward_for_clearance", values).then(() => frm.reload_doc());
			},
		});
		d.show();
	});
}

function clear_dialog(frm) {
	frappe.prompt([{ fieldname: "remarks", fieldtype: "Small Text", label: __("Clearance Remarks") }],
		(values) => frm.call("mark_cleared", values).then(() => frm.reload_doc()),
		__("Mark Technically Cleared"), __("Cleared"));
}

function follow_up_dialog(frm) {
	frappe.prompt([
		{ fieldname: "mode", fieldtype: "Select", label: __("Mode"), options: "Call\nVisit\nEmail\nWhatsApp\nMeeting\nOther", default: "Call" },
		{ fieldname: "discussion", fieldtype: "Small Text", label: __("Discussion / Outcome"), reqd: 1 },
		{ fieldname: "next_follow_up_date", fieldtype: "Date", label: __("Next Follow-up") },
	], (values) => frm.call("add_follow_up", values).then(() => frm.reload_doc()), __("Add Follow-up"), __("Save"));
}

function lost_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Mark Enquiry Lost"),
		fields: [
			{ fieldname: "lost_reason", fieldtype: "Link", options: "Opportunity Lost Reason", label: __("Reason"), reqd: 1 },
			{ fieldname: "competitor", fieldtype: "Link", options: "Competitor", label: __("Lost to Competitor") },
			{ fieldname: "competitor_price", fieldtype: "Currency", options: "INR", label: __("Competitor Price (INR)") },
			{ fieldname: "remarks", fieldtype: "Small Text", label: __("Remarks") },
		],
		primary_action_label: __("Mark Lost"),
		primary_action(values) {
			d.hide();
			frm.call("mark_lost", values).then(() => frm.reload_doc());
		},
	});
	d.show();
}

function po_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Customer PO Received"),
		fields: [
			{ fieldname: "po_no", fieldtype: "Data", label: __("PO No."), reqd: 1 },
			{ fieldname: "po_date", fieldtype: "Date", label: __("PO Date"), reqd: 1, default: frappe.datetime.get_today() },
			{ fieldname: "po_value", fieldtype: "Currency", label: __("PO Value (basic)") },
			{ fieldname: "delivery_date", fieldtype: "Date", label: __("Delivery Date (as per PO)"), reqd: 1 },
		],
		primary_action_label: __("Create Order Acknowledgement"),
		primary_action(values) {
			d.hide();
			frappe.call({
				method: "entraco_crm.order_booking.api.make_order_acknowledgement",
				args: Object.assign({ enquiry: frm.doc.name }, values),
				freeze: true,
				callback: (r) => r.message && frappe.set_route("Form", "Order Acknowledgement", r.message),
			});
		},
	});
	d.show();
}

const DESIGN_TASK_TYPES = ["Technical Clearance", "Route Survey / Site Measurement", "GA / Layout Drawing",
	"Data Sheet / Technical Submittal", "Costing / BOM Input", "Type Test / Certificates", "Other"];

function design_task_dialog(frm) {
	frappe.db.get_single_value("Entraco CRM Settings", "default_clearance_user").then((user) => {
		const d = new frappe.ui.Dialog({
			title: __("Raise Design Input Task"),
			fields: [
				{ fieldname: "task_type", fieldtype: "Select", label: __("Task"), options: DESIGN_TASK_TYPES, reqd: 1,
					default: frm.doc.forwarded_on ? "GA / Layout Drawing" : "Technical Clearance" },
				{ fieldname: "assigned_to", fieldtype: "Link", options: "User", label: __("Design Engineer"), reqd: 1,
					default: frm.doc.forward_to || user },
				{ fieldname: "required_by", fieldtype: "Date", label: __("Required By") },
				{ fieldname: "priority", fieldtype: "Select", label: __("Priority"), options: "Medium\nHigh\nLow", default: "Medium" },
				{ fieldname: "instructions", fieldtype: "Small Text", label: __("Instructions") },
			],
			primary_action_label: __("Raise"),
			primary_action(values) {
				d.hide();
				frappe.call({
					method: "entraco_crm.enquiry_management.doctype.design_input_task.design_input_task.make_design_task",
					args: Object.assign({ enquiry: frm.doc.name }, values),
					freeze: true,
					callback: (r) => {
						frappe.show_alert({ message: __("Design input task {0} raised; enquiry attachments added as inputs", [r.message]), indicator: "green" });
						frm.reload_doc();
					},
				});
			},
		});
		d.show();
	});
}

function render_design_tasks(frm, rows) {
	const field = frm.get_field("design_tasks_html");
	if (!field) return;
	if (!rows.length) {
		field.$wrapper.html(`<div class="text-muted small">${__("No design input task yet. Use Create > Design Input Task.")}</div>`);
		return;
	}
	const today = frappe.datetime.get_today();
	const body = rows.map((r) => {
		const open = ["Open", "In Progress", "Awaiting Client Input"].includes(r.status);
		const late = open && r.required_by && r.required_by < today;
		return `<tr>
		<td><a href="${frappe.utils.get_form_link("Design Input Task", r.name)}">${frappe.utils.escape_html(r.name)}</a></td>
		<td>${__(r.task_type)}</td>
		<td>${frappe.utils.escape_html(r.assigned_to || "")}</td>
		<td class="${late ? "text-danger" : ""}">${frappe.datetime.str_to_user(r.required_by) || ""}${late ? " (" + __("overdue") + ")" : ""}</td>
		<td>${__(r.status)}${r.result ? ": " + __(r.result) : ""}</td>
	</tr>`;
	}).join("");
	field.$wrapper.html(`<table class="table table-bordered table-sm small">
		<thead><tr><th>${__("Task")}</th><th>${__("Type")}</th><th>${__("Design Engineer")}</th><th>${__("Required By")}</th><th>${__("Status")}</th></tr></thead>
		<tbody>${body}</tbody></table>`);
}
