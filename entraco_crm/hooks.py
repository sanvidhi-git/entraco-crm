app_name = "entraco_crm"
app_title = "Entraco CRM"
app_publisher = "Sanvidhi Tech Pvt. Ltd."
app_description = "Busduct enquiry-to-order CRM for Entraco BKS Busduct Pvt. Ltd. on ERPNext"
app_email = "info@sanvidhi.in"
app_license = "gpl-3.0"
app_logo_url = "/assets/entraco_crm/images/entraco_crm_logo.svg"
app_home = "/desk/entraco-crm"
required_apps = ["erpnext"]

# ---------------------------------------------------------------- assets
app_include_css = "/assets/entraco_crm/css/entraco_crm.css"
app_include_js = "/assets/entraco_crm/js/crm_send.js"
# module icons for the desk dock and the sidebar headers
app_include_icons = ["/assets/entraco_crm/icons/entraco-module-icons.svg"]

# ---------------------------------------------------------------- apps screen
# frappe/apps.py::get_apps() only lists apps that declare this hook.
add_to_apps_screen = [
	{
		"name": "entraco_crm",
		"logo": "/assets/entraco_crm/images/entraco_crm_logo.svg",
		"title": "Entraco CRM",
		"route": "/desk/entraco-crm",
		"has_permission": "entraco_crm.utils.permissions.has_app_permission",
		"sequence_id": 5,
	}
]

# ---------------------------------------------------------------- install / migrate
# Role, custom fields on Quotation / Sales Order / Customer and starting masters are
# (re)created idempotently on every migrate.
after_install = "entraco_crm.setup.install.after_install"
after_migrate = "entraco_crm.setup.install.after_migrate"

# ---------------------------------------------------------------- standard doctypes
doctype_js = {
	"Quotation": "public/js/quotation.js",
	"Sales Order": "public/js/sales_order.js",
}

doc_events = {
	"Quotation": {
		"before_validate": "entraco_crm.entraco_crm.index_pricing.quotation_before_validate",
		"validate": [
			"entraco_crm.order_booking.api.quotation_validate",
			"entraco_crm.entraco_crm.index_pricing.quotation_validate",
			"entraco_crm.entraco_crm.discount_approval.quotation_validate",
		],
		"before_submit": [
			"entraco_crm.entraco_crm.index_pricing.quotation_before_submit",
			"entraco_crm.entraco_crm.discount_approval.quotation_before_submit",
		],
		"on_submit": "entraco_crm.order_booking.api.quotation_changed",
		"on_cancel": "entraco_crm.order_booking.api.quotation_changed",
		"on_update_after_submit": "entraco_crm.order_booking.api.quotation_changed",
	},
	"Sales Order": {
		"validate": "entraco_crm.order_booking.api.sales_order_validate",
		"before_submit": "entraco_crm.order_booking.api.sales_order_before_submit",
		"on_submit": "entraco_crm.order_booking.api.sales_order_on_submit",
		"on_cancel": "entraco_crm.order_booking.api.sales_order_on_cancel",
	},
	# purchase-side variance against the index (PUR-03)
	"Purchase Order": {"validate": "entraco_crm.entraco_crm.purchase_variance.set_index_variance"},
	"Purchase Receipt": {"validate": "entraco_crm.entraco_crm.purchase_variance.set_index_variance"},
	"Purchase Invoice": {"validate": "entraco_crm.entraco_crm.purchase_variance.set_index_variance"},
}

# ---------------------------------------------------------------- scheduler
scheduler_events = {
	"daily": [
		"entraco_crm.tasks.reminders.send_daily_reminders",
		"entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry.refresh_exchange_rates",
	],
}

# ---------------------------------------------------------------- jinja (print formats)
jinja = {
	"methods": [
		"entraco_crm.utils.print_utils.company_letterhead_details",
	],
}

# ---------------------------------------------------------------- data export (fixtures are created in setup, not exported)
export_python_type_annotations = False
