# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Price Index Material: a metal or critical material whose dated index rate drives busduct prices
(copper, aluminium, plating metals, steel sheet, insulation, ...)."""

import frappe
from frappe import _
from frappe.model.document import Document


class PriceIndexMaterial(Document):
	def validate(self):
		if (self.rate_validity_days or 0) < 0:
			frappe.throw(_("Rate validity cannot be negative"))
