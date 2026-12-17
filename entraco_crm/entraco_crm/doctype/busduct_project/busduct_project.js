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
		frm.add_custom_button(__("Record Design Change"), () => design_change_dialog(frm), __("Actions"));
		render_boq_coverage(frm, (frm.doc.__onload || {}).boq_coverage || {});
		const pending = (frm.doc.boq_items || []).filter((r) => r.pending_change);
		if (pending.length) {
			frm.dashboard.set_headline_alert(__("BOQ line(s) {0} changed but not yet recorded as a design revision. Use Actions > Record Design Change.",
				[pending.map((r) => r.boq_ref).join(", ")]), "orange");
		}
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
			<td>${r.quotation ? frappe.utils.escape_html(r.quotation) + " " + __("Rev. {0}", [r.quotation_revision || 0]) : ""}</td>
			<td>${frappe.utils.escape_html(r.boq_coverage || "")} ${r.boq_lines_covered ? "(" + frappe.utils.escape_html(r.boq_lines_covered) + ")" : ""}</td>
			<td>${r.design_revision || 0}${r.revision_status && r.revision_status !== "Current" ? "<br><small class='text-warning'>" + frappe.utils.escape_html(r.revision_status) + "</small>" : ""}</td>
			<td>${__(r.status)}</td>
			<td class="text-right">${r.offer_value_inr ? format_currency(r.offer_value_inr, "INR") : ""}</td>
		</tr>`).join("");
		field.$wrapper.html(`
			<div class="small mb-2">${__("{0} enquiries", [rows.length])}${won ? " &middot; <b>" + __("Order received from {0}", [frappe.utils.escape_html(won.customer_name)]) + "</b>" : ""}</div>
			<table class="table table-bordered table-sm small">
				<thead><tr><th>${__("Enquiry")}</th><th>${__("Date")}</th><th>${__("Enquirer")}</th><th>${__("Type")}</th>
				<th>${__("Office")}</th><th>${__("Quotation")}</th><th>${__("BOQ Coverage")}</th><th>${__("Design Rev.")}</th><th>${__("Status")}</th><th class="text-right">${__("Offer (INR)")}</th></tr></thead>
				<tbody>${body}</tbody>
			</table>`);
	},
});

function design_change_dialog(frm) {
	const go = () => {
		const pending = (frm.doc.boq_items || []).filter((r) => r.pending_change);
		if (!pending.length) {
			frappe.msgprint(__("First edit the project BOQ below (change quantities or ratings, add lines, or set Line Status to Deleted) and save. Then record the design change."));
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Record Design Change as Rev. {0}", [(frm.doc.design_revision || 0) + 1]),
			fields: [
				{ fieldtype: "HTML", options: `<p class="small">${__("Changed BOQ lines")}: <b>${pending.map((r) => frappe.utils.escape_html(r.boq_ref + " (" + r.pending_change + ")")).join(", ")}</b></p>
					<p class="small text-muted">${__("Enquiries are not changed. Each party stays on its current offer until it asks for a revision.")}</p>` },
				{ fieldname: "description", fieldtype: "Small Text", label: __("What changed"), reqd: 1 },
				{ fieldname: "reference", fieldtype: "Data", label: __("Client reference (drawing / letter no.)") },
				{ fieldname: "revision_date", fieldtype: "Date", label: __("Date"), default: frappe.datetime.get_today() },
			],
			primary_action_label: __("Record"),
			primary_action(v) {
				frm.call("record_design_change", v).then((r) => {
					d.hide();
					const m = r.message || {};
					frappe.msgprint({
						title: __("Design Rev. {0} recorded", [m.revision]),
						indicator: "green",
						message: m.affected && m.affected.length
							? __("Enquiries that quoted the changed lines: {0}. They stay on their current offer until the party asks for a revision.", [m.affected.join(", ")])
							: __("No enquiry has quoted the changed lines yet."),
					});
					frm.reload_doc();
				});
			},
		});
		d.show();
	};
	if (frm.is_dirty()) frm.save().then(go); else go();
}

function render_boq_coverage(frm, data) {
	const field = frm.get_field("boq_coverage_html");
	if (!data.lines || !data.lines.length) {
		field.$wrapper.html("");
		return;
	}
	const esc = frappe.utils.escape_html;
	const enquiries = data.enquiries || [];
	const head = enquiries.map((e) => `<th class="text-center" style="min-width:120px">
		<a href="${frappe.utils.get_form_link("Busduct Enquiry", e.name)}">${esc(e.customer_name || e.name)}</a>
		<div class="text-muted" style="font-weight:normal">${esc(e.boq_coverage || "")} &middot; ${__("Design Rev. {0}", [e.design_revision || 0])}
		${e.quotation ? "&middot; " + __("Offer Rev. {0}", [e.quotation_revision || 0]) : ""}</div></th>`).join("");
	const body = data.lines.map((l) => {
		const deleted = l.line_status === "Deleted";
		const cells = enquiries.map((e) => {
			const c = e.lines[l.name];
			if (!c) return `<td class="text-center text-muted">-</td>`;
			const stale = (l.changed_in_rev || 0) > (e.design_revision || 0);
			const style = stale ? "background:#f9dca4" : "background:#caecc8";
			return `<td class="text-center" style="${style}">${c.quantity || ""}${stale ? "<br><small>" + __("on old design") + "</small>" : ""}</td>`;
		}).join("");
		return `<tr${deleted ? ' class="text-muted" style="text-decoration:line-through"' : ""}>
			<td><b>${esc(l.boq_ref)}</b></td><td>${esc(l.product_type || "")} ${l.rating_amp ? l.rating_amp + " A" : ""}</td>
			<td class="text-right">${l.quantity || ""} ${esc(l.uom || "")}</td>
			<td class="text-center">${l.changed_in_rev || 0}${l.pending_change ? ' <span class="indicator-pill orange">' + __("not recorded") + "</span>" : ""}</td>${cells}</tr>`;
	}).join("");
	field.$wrapper.html(`<div class="small mb-2"><b>${__("BOQ coverage by enquiry")}</b> &middot; ${__("Project design Rev. {0}", [data.design_revision])}
		&middot; <span style="background:#caecc8;padding:0 4px">${__("quoted on current design")}</span>
		<span style="background:#f9dca4;padding:0 4px">${__("quoted on an older design")}</span></div>
		<div style="overflow-x:auto"><table class="table table-bordered table-sm small">
		<thead><tr><th>${__("BOQ Ref.")}</th><th>${__("Type / Rating")}</th><th class="text-right">${__("BOQ Qty")}</th><th class="text-center">${__("Changed in Rev.")}</th>${head}</tr></thead>
		<tbody>${body}</tbody></table></div>`);
}
