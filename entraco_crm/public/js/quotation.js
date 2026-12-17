// Entraco CRM: quotation made from a Busduct Enquiry (format F-Sales-02), with index-linked pricing on
// metals and critical materials (Price Index Rate)
const PRICING = "entraco_crm.entraco_crm.index_pricing";

frappe.ui.form.on("Quotation", {
	setup(frm) {
		frm.set_query("busduct_enquiry", () => ({
			filters: Object.assign(
				{ status: ["not in", ["Lost", "Cancelled", "Regretted", "Order Received"]] },
				frm.doc.quotation_to === "Customer" && frm.doc.party_name ? { customer: frm.doc.party_name } : {}
			),
		}));
		frm.set_query("material", "material_content", () => ({ filters: { enabled: 1, index_type: "Material Rate" } }));
		frm.set_query("pv_formula", () => ({ filters: { enabled: 1 } }));
		frm.set_query("busduct_type", "items", () => ({ filters: { enabled: 1 } }));
		frm.set_query("content_bom", "items", () => ({ filters: { is_active: 1, docstatus: 1 } }));
	},
	refresh(frm) {
		if (window.entraco_crm && entraco_crm.add_send_button && frm.doc.docstatus === 1) entraco_crm.add_send_button(frm);
		discount_approval(frm);
		if (frm.doc.docstatus === 1 && frm.doc.busduct_enquiry && ["Open", "Replied", "Partially Ordered"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Order Acknowledgement (PO received)"), () => {
				frappe.set_route("Form", "Busduct Enquiry", frm.doc.busduct_enquiry);
				frappe.show_alert(__("Use Create > Order Acknowledgement on the enquiry"));
			}, __("Create"));
		}
		const linked = (frm.doc.items || []).some((r) => r.metal_linked);
		if (frm.doc.docstatus !== 0 || frm.is_new() || !linked) return;

		const call = (method, args) => frappe.call({ method: `${PRICING}.${method}`, args, freeze: true, callback: () => frm.reload_doc() });
		frm.add_custom_button(__("Refresh Index Rates"), () => call("refresh_index_rates", { quotation: frm.doc.name }), __("Index Pricing"));
		frm.add_custom_button(__("Load Material Content from BOM"), () => bom_dialog(frm), __("Index Pricing"));
		frm.add_custom_button(__("Reload Material Content from Items"), () => {
			frappe.confirm(__("Replace the material content of all index-linked lines with the items' Index Materials?"),
				() => call("reload_content_from_items", { quotation: frm.doc.name }));
		}, __("Index Pricing"));

		if (frm.doc.below_floor && !frm.doc.floor_approved_by && frappe.user.has_role(["Sales Manager", "System Manager"])) {
			frm.add_custom_button(__("Approve Below Floor"), () => {
				frappe.prompt([{ fieldname: "remarks", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }], (v) => {
					call("approve_below_floor", { quotation: frm.doc.name, remarks: v.remarks });
				}, __("Approve Below-floor Price"), __("Approve"));
			}, __("Index Pricing"));
		}

		const notes = [];
		if (frm.doc.below_floor && !frm.doc.floor_approved_by) {
			notes.push(__("Row(s) {0} are below the floor price: a Sales Manager must approve before submit.", [frm.doc.below_floor_rows]));
		}
		frappe.call({ method: `${PRICING}.get_stale_materials`, args: { quotation: frm.doc.name } }).then((r) => {
			if ((r.message || []).length) {
				notes.push(__("Index rates past their validity: {0}. Refresh Index Rates before sending.", [r.message.join("; ")]));
			}
			if (notes.length) frm.dashboard.set_headline_alert(notes.join("<br>"), "orange");
		});
	},
});

frappe.ui.form.on("Quotation", "price_basis", (frm) => {
	if (frm.doc.price_basis === "Price Variation Clause" && !frm.doc.pv_formula && frm.doc.quotation_to === "Customer" && frm.doc.party_name) {
		frappe.db.get_value("Customer", frm.doc.party_name, "pv_formula").then((r) => {
			if (r.message && r.message.pv_formula) frm.set_value("pv_formula", r.message.pv_formula);
		});
	}
});

frappe.ui.form.on("Quotation Item", {
	metal_linked(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.metal_linked) {
			frappe.show_alert({
				message: __("Rate is worked out on save: material content x index rate for each material + conversion value. Content comes from the item's Index Materials."),
				indicator: "blue",
			});
		}
	},
});

// discount approval limits (Entraco CRM Settings > Discount Approval)
function discount_approval(frm) {
	if (frm.doc.docstatus !== 0 || frm.is_new() || !frm.doc.max_discount_pct) return;
	frappe.call({ method: "entraco_crm.entraco_crm.discount_approval.get_my_discount_limit" }).then((r) => {
		const lim = r.message || {};
		if (!lim.configured) return;
		const pct = frm.doc.max_discount_pct;
		const approved = frm.doc.discount_approved_by && frm.doc.discount_approved_pct >= pct - 0.005;
		if (approved || pct <= lim.limit + 0.005 && !frm.doc.discount_approval_required) return;
		if (pct <= lim.limit + 0.005) {
			frm.add_custom_button(__("Approve Discount"), () => {
				frappe.prompt([{ fieldname: "remarks", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }], (v) => {
					frappe.call({ method: "entraco_crm.entraco_crm.discount_approval.approve_discount",
						args: { quotation: frm.doc.name, remarks: v.remarks }, freeze: true, callback: () => frm.reload_doc() });
				}, __("Approve Discount of {0}%", [pct]), __("Approve"));
			});
		}
		frm.dashboard.add_comment(__("Discount of {0}% needs approval before submit (your limit: {1}%).", [pct, lim.limit]), "orange", true);
	});
}

// material content of an index-linked line from a standard BOM (raw materials summed by price index)
function bom_dialog(frm) {
	const lines = (frm.doc.items || []).filter((r) => r.metal_linked);
	const d = new frappe.ui.Dialog({
		title: __("Load Material Content from BOM"),
		fields: [
			{ fieldname: "line_no", fieldtype: "Select", label: __("Line"), reqd: 1,
				options: lines.map((r) => ({ value: String(r.idx), label: `${r.idx}: ${r.busduct_type || ""} ${r.busduct_rating || ""} ${r.item_code}` })),
				default: lines.length ? String(lines[0].idx) : null },
			{ fieldname: "bom", fieldtype: "Link", options: "BOM", label: __("BOM"), reqd: 1,
				get_query: () => ({ filters: { is_active: 1, docstatus: 1 } }),
				onchange() {
					const bom = d.get_value("bom");
					if (!bom) return;
					frappe.call({ method: "entraco_crm.entraco_crm.bom_content.get_bom_content", args: { bom } }).then((r) => {
						const m = r.message || {};
						const rows = Object.entries(m.content || {}).map(([k, v]) => `<tr><td>${frappe.utils.escape_html(k)}</td><td class="text-right">${format_number(v, null, 3)}</td></tr>`).join("");
						const miss = (m.unmapped || []).length ? `<div class="text-muted small mt-2">${__("Not mapped to an index (left out)")}: ${frappe.utils.escape_html(m.unmapped.join(", "))}</div>` : "";
						d.fields_dict.preview.$wrapper.html(`<table class="table table-sm small"><thead><tr><th>${__("Material")}</th><th class="text-right">${__("Qty per unit")}</th></tr></thead><tbody>${rows}</tbody></table>${miss}`);
					});
				} },
			{ fieldname: "preview", fieldtype: "HTML" },
		],
		primary_action_label: __("Load"),
		primary_action(v) {
			d.hide();
			frappe.call({ method: "entraco_crm.entraco_crm.bom_content.load_content_from_bom",
				args: { quotation: frm.doc.name, line_no: v.line_no, bom: v.bom }, freeze: true, callback: () => frm.reload_doc() });
		},
	});
	d.show();
}
