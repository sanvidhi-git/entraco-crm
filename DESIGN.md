# Entraco CRM (`entraco_crm`) — design notes

Why the enquiry-to-order flow is built the way it is, on Frappe / ERPNext v16.

## 1. A custom enquiry, not ERPNext Lead / Opportunity

The sales team runs on the *Enquiry Register* (F-SALES-01): technical clearance dates, days to clear and to
submit, make approved / not approved, product columns (sandwich, resin cast, combined, lighting, busbars,
others) and offer values in INR / USD / EUR. ERPNext's Lead and Opportunity carry none of this and add a
lead-qualification stage the business does not use. **Busduct Enquiry** is therefore its own doctype, and the
standard Quotation and Sales Order are kept for pricing, taxes, GST and everything downstream.

Open BRD question (ch. 4.7, Frappe CRM vs ERPNext CRM): this app does not depend on either; it can sit beside
Frappe CRM later if Entraco wants its sales UI.

## 2. One project, many enquirers

`Busduct Project` is the *original client project*. Each contractor, OEM or the client itself who enquires gets
its own `Busduct Enquiry` linked to that project, with its own enquirer, quotation and outcome. This gives:

* the *Other enquiries on this project* table on every enquiry (who else has asked, at what offer, status),
* the duplicate check on project + enquirer (warn / block / off),
* the *Project Enquiry Summary* report (project → enquirers, lowest offer, who won).

A new enquirer is captured as plain text on the enquiry and becomes an ERPNext Customer (with Contact and
Address) only when it is quoted (*Create > Customer*), so the customer master is not filled with every enquirer.

## 3. Status is derived

`status` is read-only and recomputed on every save from the linked documents, in this order: submitted sales
order → Order Received; lost → Lost; hold / regret / cancelled (the one manual field); acknowledgement
approved → PO Received; submitted quotation → Quoted; cleared → Technically Cleared; forwarded → Under
Technical Clearance; else Open. Hooks on Quotation and Sales Order (submit, cancel, update after submit)
refresh the enquiry, so cancelling a document moves the enquiry back.

## 4. Quotation revisions

ERPNext's cancel-and-amend is the revision mechanism (Q-0001 → Q-0001-1). `quotation_revision` (Rev. on the
F-Sales-02 print) is 0 for a new quotation and the amended-from revision + 1 after that. The enquiry always
points at its latest submitted quotation, and the offer value is the quotation's net (basic) total in its
currency, converted to INR for the registers.

Lines made from enquiry rows without an item code use one non-stock item, `BUSDUCT-ETO` (created on first
use, changeable in settings), with the product, rating, conductor, voltage, IP and configuration in the line
description. When the item master and variants (BRD SAL-02, product configurator) are ready, rows can carry
the real item code.

## 5. Order acknowledgement = contract review

F-SALES-06 doubles as the ISO 9001 cl. 8.2.3 *review of requirements* (BRD CRM-C03). It is submittable: four
review points (technical, commercial, payment terms, delivery) must be ticked, and only a Sales Manager can
submit (approve). The sales order is made from the approved acknowledgement (customer PO no. / date, delivery
date, job no. carried across), and a sales order made from an enquiry's quotation is blocked at submit if no
approved acknowledgement exists (switchable in settings).

## 6. v16 navigation

v16 has two desk navigations. This app ships for both:

* **Apps** (the default on new sites): `add_to_apps_screen` with the app logo; a `Dock`
  (`entraco_crm/dock/`) with three rail buttons and their own module icons (`public/icons/entraco-module-icons.svg`,
  loaded by `app_include_icons`); one `Sidebar` per module (`<module>/sidebar/`).
* **Desktop Icons** (the retiring grid): `desktop_icon/` (app icon + two child icons) with solid / subtle SVGs
  in `public/icons/desktop_icons/`, and the old-format `workspace_sidebar/` files that earlier v16 releases read.

## 7. Index-linked pricing (metals and critical materials)

* Any number of materials per line. A Quotation Item cannot hold a child table, so the content sits in a
  quotation-level table (`material_content`) keyed to its line by a hidden `line_key` on the item row. The key is
  copied to the Sales Order Item by field name, and so is the table. A content row added by hand names its line by
  line no.; on save it is given that line's key.
* `material_basis` holds one rate per material used (rate, date, source, the Price Index Rate record). Rates are
  fetched once, as on the quotation's pricing date (`metal_rate_date`); saving an old draft does not silently
  re-price it. Re-pricing is deliberate (*Refresh Index Rates* clears the basis and sets today's date).
* Each material has its own validity because indices move at different speeds (LME / MCX daily, JPC steel
  monthly, insulation by supplier price list). Submit is blocked only for the materials whose basis rate is past
  its validity.
* Pricing runs in the Quotation's `before_validate` hook: an index-linked line gets `price_list_rate = sum(qty x
  rate) + conversion` and `rate = 0`, so ERPNext's own calculation applies any discount and works out the totals.
  `validate` then adds the totals and flags lines whose final rate is below the floor.
* Floor approval records the net total it was approved at. A later, lower net total clears it.
* The order acknowledgement can adjust the basis in the contract review. The sales order takes the
  acknowledgement's basis and the quotation's content, both read-only.
* PV formulas are masters mapped to the customer, but the quotation keeps a frozen copy (method, fixed %, lags,
  ceiling, threshold, and for IEEMA each index's base value and date in `pv_components`). Changing a formula or
  a customer's mapping later does not change an order already taken. IEEMA PV applies to the value of every
  dispatched line (`base_net_amount`), and straight-index PV only to index-linked lines with content. Threshold and
  ceiling apply per dispatch line.
* Price variation is a statement, not an automatic invoice: the PV clause wording (reference date, threshold,
  weights; BRD 5.7) is still to be confirmed per customer, so accounts raise the PV invoice or
  credit note from the statement. The *Price Variation Applies* flag on a material keeps it out of PV when the
  clause does not cover it.
* Fieldnames keep the `metal_` prefix of the first copper / aluminium-only version (for example `metal_linked`,
  `metal_rate_date`), with labels that read "index". Fields that version had and this one does not are removed on
  migrate.
* Material content from a BOM (SAL-02, calculated): a quotation line (or the enquiry line it is made from) can name
  a standard BOM (*Material Content from BOM*). The BOM is exploded; each raw material mapped to a Price Index on
  its Item (Purchase Price Index x index units per stock unit), or carrying its own Index Materials, adds to that
  index; the sum divided by the BOM quantity is the content per unit. Unmapped raw materials (fasteners) are left
  out and listed. Order of use for a line with no content: its BOM, the item's Index Materials, the item's default
  BOM. Changing the BOM on a line reloads its content; *Index Pricing > Load Material Content from BOM* sets it
  for one line with a preview. An enquiry line's conductor kg, if entered, replaces the BOM's conductor.

## 7a. Busduct type per line

* One enquiry can hold several busduct types, so the type is a Link to the **Busduct Type** master on each
  enquiry line (users add new types from the dropdown), not checkboxes on the enquiry. The enquiry keeps a
  read-only *Busduct Types* summary. The type is copied to the data sheet, quotation, order acknowledgement and
  sales order lines (`busduct_type`).
* The F-SALES-01 register keeps its fixed columns; each Busduct Type names the register column it falls under.
* Patch `v1.busduct_type_per_line` seeds types from the values in use and back-fills the summary and the lines of
  existing quotations, acknowledgements and sales orders.
* A line's conductor (copper or aluminium) replaces the item's conductor metals in its index content.

## 7b. Design input tasks (CRM-06 / CRM-C02)

* **Design Input Task** (DIT-YY-#####) is raised from the enquiry (*Create > Design Input Task*) to a design
  engineer: task type (technical clearance, route survey, GA / layout drawing, data sheet, costing / BOM input,
  type test, other), required-by date (Settings default, not later than the offer due date), priority and
  instructions. The enquiry's attachments (SLD, BOQ, layout) are copied in as its input documents.
* The engineer gets it as an assignment (to-do). Status: Open, In Progress, Awaiting Client Input, Completed
  (needs a result), Cancelled. The enquiry's Clearance & Offer tab lists its tasks with status and overdue dates;
  the daily job reminds the enquiry owner of overdue tasks.
* *Forward for Technical Clearance* now raises a Technical Clearance task. Completing it as Cleared (or with
  deviations) clears the enquiry; *Mark Technically Cleared* on the enquiry closes the task. A patch turns open
  clearance requests into tasks. Settings can block quotation submit while design tasks are open.

## 7c. Discount approval limits (SAL-08)

* Entraco CRM Settings holds a table of roles and the highest discount each may give without approval (seeded:
  Sales User 5%, Sales Manager 10%, System Manager 100%). Empty table = control off.
* A quotation's discount is its highest line discount against the list / index price, or the overall discount
  with any additional discount, whichever is higher (`max_discount_pct`). Lines made from an enquiry take the
  enquiry rate as their list price, so they start at no discount.
* Above the submitter's limit, submit is blocked until a user whose limit covers it uses *Approve Discount*
  (approver, %, reason are recorded). A larger discount later drops the approval. The below-floor approval stays
  separate.

## 7d. Purchase-side variance (PUR-03)

* A bought-in raw material is mapped to a Price Index on its Item (*Purchase Price Index*, with index units per
  stock unit). Purchase order, receipt and invoice lines store the index rate on the document date, the purchase
  rate per stock unit and the variance in % and amount (company currency).
* A purchase order line above the index by more than the Settings % shows a warning (not a block).
* Report *Purchase Index Variance*: by line, material or supplier, for orders, receipts or invoices.

## 7e. Email and WhatsApp (CRM-10)

* **CRM Message Template** per document (enquiry, quotation, order acknowledgement, sales order, design input
  task): recipient (customer contact, design engineer, enquiry owner), subject and message in Jinja,
  `{{ pdf_link }}` for a shareable PDF link (Document Share Key, valid for the days in Settings), print format.
* *Send by Email / WhatsApp* on those forms renders the template. Email goes through the site's outgoing email
  account as a Communication with the PDF attached. WhatsApp: until the Frappe WhatsApp app is installed on site,
  a click-to-chat link (wa.me) opens WhatsApp with the text and the send is logged on the record; with the app
  (Settings > WhatsApp Sending = Frappe WhatsApp App) a *WhatsApp Message* is created and sent through the
  WhatsApp Business API, using the template's approved WhatsApp template name if given.

## 7f. Project BOQ, partial enquiries and party-wise offer revisions

* **Project BOQ** (`Project BOQ Item` on Busduct Project): the client's full busduct BOQ, one line per BOQ ref.
  An enquiry takes all or only some lines (*Get Items from Project BOQ*, offered automatically on a new enquiry);
  `Busduct Enquiry Item.project_boq_row` links back. The enquiry shows **BOQ Coverage** (Full / Partial / Not from
  BOQ) and "n of m" lines, judged against the BOQ of the design revision it is based on (`boq_at_revision`).
* **Design revisions**: once enquiries exist, BOQ edits mark lines `pending_change` (Added / Changed / Deleted).
  *Actions > Record Design Change* closes them as the next `design_revision` (log in `Project Design Revision`,
  with the enquiries quoting those lines). Lines used by enquiries cannot be removed, only set to Deleted.
* **Nobody is moved automatically**: each enquiry keeps `design_revision`; `revision_status` flags enquiries whose
  quoted lines changed later. *Log Revision Request* (`Enquiry Revision Request`) is used only for a party that
  asks; it can update that enquiry's lines to the current BOQ. The next quotation from the enquiry is the next
  revision (`previous_quotation`, `quotation_revision`, `design_revision` on Quotation); submitting it closes the
  open requests. The project form shows a BOQ x enquiry coverage matrix (green current, amber older design).

## 7g. Multi-currency enquiries and exchange gain / loss

* An enquiry can be in any currency. Until a quotation is submitted it is valued at today's rate (Currency
  Exchange, else ERPNext's lookup: `utils/currency.get_rate`); the submitted quotation's rate then becomes the
  **rate at quote** (`conversion_rate`, `quote_rate_date`).
* Index rates are INR. A foreign-currency quotation gets its exchange rate before pricing
  (`index_pricing.set_exchange_rate`) and carries material cost per unit at that rate; content, basis and PV stay INR.
* On sales order submit the enquiry stores `order_value_fc` and `order_exchange_rate`; `set_exchange_values` gives
  **gain / (loss) quote to order** and, at today's rate, the unrealised gain / (loss) on the open offer or order
  (daily job `refresh_exchange_rates`).
* Report **Exchange Gain or Loss**: per foreign-currency enquiry, quote to order, order to invoice (invoice rates vs
  order rate), realised on payment (`Payment Entry Reference.exchange_gain_loss`), and unrealised as on a date
  (unbilled order and unpaid foreign-currency receivables re-valued).
* Reports with **Show Amounts In** (Base Currency (INR) / Quoted Currency): PO Register, Project Enquiry Summary,
  Enquiry Conversion Summary (one line per currency in quoted mode), Marketing Plan vs Achievement, Lost Order
  Register, Price Variation Statement. Enquiry Register keeps the F-SALES-01 INR / USD / EUR columns and adds other
  currency, rate at quote, INR value and exchange gain / loss.

## 8. Not in this phase (BRD references)

* Sales targets per salesperson / office.
* Warranty certificate (F-Sales-07): excluded for now at Entraco's request (16 Dec 2026).
