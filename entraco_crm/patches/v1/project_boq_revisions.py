"""Project BOQ, design revisions and offer revision requests: add the new Quotation fields and set
the BOQ coverage of existing enquiries (none of them come from a BOQ yet)."""

import frappe


def execute():
	from entraco_crm.setup.install import setup

	setup()
	frappe.db.sql("""update `tabBusduct Enquiry` set boq_coverage = 'Not from BOQ'
		where ifnull(busduct_project, '') != '' and ifnull(boq_coverage, '') = ''""")
