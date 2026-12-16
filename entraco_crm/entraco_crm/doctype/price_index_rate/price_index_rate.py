# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Price Index Rate (BRD SAL-01): dated rate of an indexed material (metal, steel, insulation, ...) with its source.
Quotations price index-linked lines from the latest rate on or before their pricing date."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PriceIndexRate(Document):
	def validate(self):
		if flt(self.rate) <= 0:
			frappe.throw(_("Rate must be greater than zero"))
		if not frappe.db.get_value("Price Index Material", self.material, "enabled"):
			frappe.throw(_("Material {0} is disabled").format(self.material))
		dupe = frappe.db.get_value("Price Index Rate", {"material": self.material, "rate_date": self.rate_date,
			"source": self.source, "name": ("!=", self.name or "")})
		if dupe:
			frappe.throw(_("{0} rate from {1} for {2} is already recorded in {3}").format(
				self.material, self.source, frappe.format(self.rate_date, "Date"), dupe))
