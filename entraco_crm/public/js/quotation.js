// Entraco CRM: quotation made from a Busduct Enquiry (format F-Sales-02), with metal-linked pricing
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
		const metal_lines = (frm.doc.items || []).some((r) => r.metal_linked);
		if (frm.doc.docstatus !== 0 || frm.is_new() || !metal_lines) return;

		frm.add_custom_button(__("Refresh Metal Rates"), () => {
			frappe.call({
				method: "entraco_crm.entraco_crm.metal_pricing.refresh_metal_rates",
				args: { quotation: frm.doc.name },
				freeze: true,
				callback: () => frm.reload_doc(),
			});
		}, __("Metal Pricing"));

		if (frm.doc.below_floor && !frm.doc.floor_approved_by && frappe.user.has_role(["Sales Manager", "System Manager"])) {
			frm.add_custom_button(__("Approve Below Floor"), () => {
				frappe.prompt([{ fieldname: "remarks", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }], (v) => {
					frappe.call({
						method: "entraco_crm.entraco_crm.metal_pricing.approve_below_floor",
						args: { quotation: frm.doc.name, remarks: v.remarks },
						freeze: true,
						callback: () => frm.reload_doc(),
					});
				}, __("Approve Below-floor Price"), __("Approve"));
			}, __("Metal Pricing"));
		}

		const notes = [];
		if (frm.doc.below_floor && !frm.doc.floor_approved_by) {
			notes.push(__("Row(s) {0} are below the floor price: a Sales Manager must approve before submit.", [frm.doc.below_floor_rows]));
		}
		frappe.db.get_single_value("Entraco CRM Settings", "metal_rate_validity_days").then((days) => {
			if (days && frm.doc.metal_rate_date && frappe.datetime.get_day_diff(frappe.datetime.get_today(), frm.doc.metal_rate_date) > days) {
				notes.push(__("Metal rates of {0} are older than {1} days: Refresh Metal Rates before sending.",
					[frappe.datetime.str_to_user(frm.doc.metal_rate_date), days]));
			}
			if (notes.length) frm.dashboard.set_headline_alert(notes.join("<br>"), "orange");
		});
	},
});

frappe.ui.form.on("Quotation Item", {
	metal_linked(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.metal_linked) {
			frappe.show_alert({ message: __("Rate is worked out on save: metal kg x metal rate + conversion value"), indicator: "blue" });
		}
	},
});
