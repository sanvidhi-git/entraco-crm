# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""PV Formula: how price variation is worked out for a customer.

* Straight Index: each covered material's content in the dispatched qty x (index rate on the reference date - basis rate).
* IEEMA: P = P0 / 100 x [F + a (A / A0) + b (B / B0) + ...] - P0 on the dispatched value P0, with F the fixed portion,
  a, b... the weights (%) of the indices A, B... and A0, B0... their values on the base date.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PVFormula(Document):
	def validate(self):
		seen = set()
		for row in self.components:
			if row.price_index in seen:
				frappe.throw(_("Row {0}: {1} is listed twice").format(row.idx, row.price_index))
			seen.add(row.price_index)
			index_type = frappe.db.get_value("Price Index", row.price_index, "index_type")
			if self.method == "IEEMA" and flt(row.weight_pct) <= 0:
				frappe.throw(_("Row {0}: give the weight (%) of {1}").format(row.idx, row.price_index))
			if self.method == "Straight Index":
				if index_type != "Material Rate":
					frappe.throw(_("Row {0}: a straight-index formula covers material rates only; {1} is a published index").format(
						row.idx, row.price_index))
				row.weight_pct = 0
		if self.method == "IEEMA":
			if not self.components:
				frappe.throw(_("An IEEMA formula needs at least one index with its weight"))
			total = sum(flt(r.weight_pct) for r in self.components)
			if total > 100:
				frappe.throw(_("Weights add up to {0}%; they cannot exceed 100%").format(total))
			self.fixed_portion_pct = 100 - total
		else:
			self.fixed_portion_pct = 0
		for field in ("ceiling_pct", "threshold_pct", "base_lag_days", "reference_lag_days"):
			if flt(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative").format(self.meta.get_label(field)))
