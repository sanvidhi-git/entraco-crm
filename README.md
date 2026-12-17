# Entraco CRM (`entraco_crm`)

Frappe / ERPNext v16 app for **Entraco BKS Busduct Pvt. Ltd.**, Nashik: the busduct sales process from the
first enquiry to the sales order. Built by Sanvidhi Tech Pvt. Ltd.; the code is owned by Entraco BKS.

Busduct is engineered to order for a client's project, and the same project is usually enquired by several
EPC / MEP contractors and OEMs (panel builders) — or by the client directly. Every enquiry is therefore
registered against one **Busduct Project** (the original client project) and names its own enquirer, so the
sales team sees in one place who asked, who was quoted at what value, and who placed the order.

The forms follow Entraco's ISO 9001 sales formats (master lists L-Sales-01 and L-MKT-02):

| Format | Name | In the app |
|--------|------|------------|
| (project) | Client BOQ and design revisions | **Project BOQ** on the Busduct Project; each enquiry takes all or some BOQ lines; design changes recorded as revisions, and only parties who ask get a revised offer |
| (all) | Multi-currency | enquiries and offers in any currency; exchange gain / loss from quote to order, invoice and payment (report *Exchange Gain or Loss*); reports in quoted currency or base INR |
| F-SALES-01 | Enquiry Register | **Busduct Enquiry** (one record per enquiry) and report *Enquiry Register* in the same column layout |
| F-SALES-02 | Quotation (prices / summary) | standard **Quotation** made from the enquiry, revision number, print format *Busduct Quotation* |
| F-SALES-03 | Data Sheet | **Busduct Data Sheet** (sections 1–14 of the format), print format *Busduct Data Sheet* |
| F-SALES-04 | PO Register | report *PO Register* (from sales orders) |
| F-SALES-05 | Client List | report *Client List* (customer, project, what was supplied) |
| F-SALES-06 | Internal Order Acknowledgement | **Order Acknowledgement** (job no., PO, delivery, drawing / technical / site contacts, contract review), print format *Order Acknowledgement* |
| F-MKT-01 | Marketing Plan vs Achievement | report *Marketing Plan vs Achievement* (expected vs actual finalisation, with chart) |
| F-MKT-02 | Lost Order Register | *Mark Lost* on the enquiry (reason, competitor, competitor price) and report *Lost Order Register* |

## Index-linked pricing (metals and critical materials)

Busduct prices move with copper and aluminium, and also with plating metals, steel sheet and insulation. The app
prices a busduct line from its content of every indexed material (BRD chapter 5):

* **Price Index**: every index the app uses, of two types. A *Material Rate* is the price of a metal or material
  per UOM and prices quotation lines; 17 are installed, which Entraco can edit or add to. They cover conductor
  metals (Copper, Aluminium), plating and alloying metals (Tin, Silver, Nickel, Zinc, Brass), structural metals
  (Aluminium Alloy Extrusion, Steel CRCA / GI sheet, HR / MS sections, Stainless Steel) and insulation and polymers
  (Epoxy Powder Coating, Polyester Film, Aramid Paper, PVC / Heat Shrink Sleeve, FRP / SMC / DMC Insulators). A
  *Published Index* is a value used only in PV formulas; IEEMA Copper Wire Bars, IEEMA Aluminium EC Ingots, IEEMA CRCA
  Sheet, WPI All Commodities and CPI-IW All India are installed. Each index has its source (MCX, LME, IEEMA, JPC,
  WPI, CPI-IW, supplier quote) and its own rate validity.
* **PV Formula**: how price variation is worked out, mapped per customer (*Customer > PV Formula*, with a default in
  Settings). *Straight Index*: each covered material's content in the dispatched qty x (index rate on the reference
  date - basis rate). *IEEMA*: P = P0 / 100 x [F + a (A / A0) + b (B / B0) + ...] - P0 on the dispatched value, with
  fixed portion F, weights a, b... and base values A0, B0... Each formula has base and reference lags (days), a
  ceiling and a threshold. Three are installed: Straight Index - All Materials, IEEMA - Copper Busduct and IEEMA -
  Aluminium Busduct. The IEEMA weights are placeholders until Entraco confirms them. A quotation for a mapped
  customer is made on the price-variation clause with that formula. Its method, limits and IEEMA base values are
  frozen on the quotation and carried to the order acknowledgement and the sales order.
* **Price Index Rate**: the dated rate of a material, with its source and reference. Quotations use the latest
  rate on or before their pricing date.
* **Index Materials** on the Item: how much of each material is in one stock unit. An enquiry line with a
  conductor becomes an **index-linked quotation line**. Its content is the enquiry's conductor kg plus the
  item's other materials, and it can be edited (or extended with more materials) on the quotation:
  `rate = sum(material qty / unit x index rate) + conversion value / unit`, less any discount. The quotation shows
  the **basis rate of each material** (rate, date, source, total quantity in the offer), the indexed material value
  and the conversion value.
* **Floor price**: indexed material cost x (1 + minimum conversion margin %, default 15). A line below the floor
  cannot be submitted until a Sales Manager uses *Index Pricing > Approve Below Floor*. A further price cut drops
  that approval.
* **Stale rate**: a quotation cannot be submitted while any basis rate is older than that material's validity.
  *Index Pricing > Refresh Index Rates* re-prices the draft at today's rates.
* **Price basis**: Firm or Price Variation Clause. The basis rates go to the order acknowledgement (editable in
  the order review) and are locked on the sales order, together with the material content of each line.
* **Reports**: *Price Variation Statement* (for each dispatch on a PV-clause order, by its frozen formula: one row
  per material (straight index) or per index (IEEMA); positive to invoice, negative to credit) and *Open Order Material
  Exposure* (undelivered content of each material on open orders at today's rate: margin impact on firm orders,
  recoverable PV on PV orders). Copper and aluminium rate-trend charts sit on the home workspace.

| Module | Owns |
|--------|------|
| Entraco CRM | Busduct Project, Consultant, Market Sector, Sales Office, Price Index, Price Index Rate, PV Formula, Entraco CRM Settings; index pricing logic; home workspace, dock |
| Enquiry Management | Busduct Enquiry (+ items, follow-ups), Busduct Data Sheet, Busduct Type; 5 registers; quotation and data-sheet prints |
| Order Booking | Order Acknowledgement (+ items); PO Register, Client List, Price Variation Statement, Open Order Material Exposure; acknowledgement print |

Standard ERPNext doctypes used: Customer, Contact, Address, Quotation, Sales Order, Item, Competitor,
Opportunity Lost Reason. Custom fields (created on migrate): Item (Index Materials table); Quotation (enquiry, project,
subject, Rev., price basis, pricing date, material basis and material content tables, indexed material and
conversion totals, floor approval); Quotation Item and Sales Order Item (type / rating, dimensions, index-linked,
conversion value, indexed material cost, floor rate, indexed material value); Sales Order (enquiry, project, order
acknowledgement, job no., locked basis and content); Customer
(busduct party type, PV formula).

Roles: ERPNext **Sales User** (registers and quotes), **Sales Manager** (approves order acknowledgements,
reopens enquiries, settings) and the new **CRM Design Engineer** (technical clearance and data sheets).
Office-wise visibility is set with standard User Permissions on *Sales Office*.

## Install

```bash
cd ~/frappe-bench
bench get-app https://github.com/sanvidhi-git/entraco-crm
bench --site <site> install-app entraco_crm
bench --site <site> migrate
bench build --app entraco_crm
```

Then open **Entraco CRM Settings**: default company, default sales office, the design engineer who receives
clearance requests, duplicate check mode, minimum conversion margin and default index-rate validity. Review the materials in **Price Index**, enter
today's rates in **Price Index Rate**, and set the Index Materials on busduct items. Starting masters (14 market sectors, sales offices Ahmedabad /
Kolkata / Thane / Nashik HO, 8 lost-order reasons) are created on install and can be edited.

Also in Settings: **discount limits by role** (seeded 5% / 10% / 100%), design task due days, the purchase-variance
warning %, and **WhatsApp sending** (click-to-chat link until the Frappe WhatsApp app is installed on site, then the
app). Message texts are in **CRM Message Template**. Email needs an outgoing Email Account on the site. Map bought-in
raw materials to a *Purchase Price Index* on the Item for the purchase-variance report.

## Demo data

```bash
bench --site <demo-site> execute entraco_crm.demo.loader.load
# demo users get a password only if you pass one:
bench --site <demo-site> execute entraco_crm.demo.loader.load --kwargs "{'password': '<password>'}"
```

Creates Entraco BKS Busduct Pvt Ltd (GSTIN 27AACCE0896P1Z1, MIDC Satpur, Nashik; through the setup wizard on a
fresh site), four demo users (two sales executives, a sales manager, a design engineer, all `@example.com`),
four months of index rates (copper, aluminium, tin, CRCA, GI, epoxy, extrusion; IEEMA, WPI, CPI-IW monthly) and
USD / EUR / AED exchange rates, raw materials with their price index and two standard BOMs, consultants,
competitors and seven fictional client projects (one with a project BOQ and a design change), then fifteen
enquiries in every state: open, under clearance with design tasks, cleared with a data sheet, quoted (firm,
straight-index PV, IEEMA PV, budgetary, EUR), revised after a design change, lost, on hold, PO received with the
OA in draft or approved, orders with a part dispatch and its PV, a USD order with invoice and part payment, and a
raw-material PO with index variance. Dates are relative to the day it is run. Safe to run again: it only adds
what is missing (enquiries are keyed by customer reference DEMO-E01 to DEMO-E15). Use a demo site, not the live one.

## Test

```bash
bench --site <test-site> execute entraco_crm.tests.scenario_enquiry_to_order.run
```

The scenario (63 checks) registers a client project, enquiries from a contractor and an OEM for it, the
duplicate check, clearance through design input tasks (inputs from the enquiry's attachments, overdue reminder),
data sheet, customer creation, index rates, an index-linked quotation on copper, steel,
epoxy and tin (price, floor block and approval, missing-rate block, per-material stale-rate block and refresh), discount approval limits by role, revision, follow-up reminder, sending the quotation on WhatsApp
from its template with a PDF link that opens without login, a lost order, order
acknowledgement with contract review and material basis, the sales-order block, the sales order with the basis
locked, a dispatch with its straight-index price variation and open-order exposure, an IEEMA-formula customer (base
values frozen, PV with ceiling and threshold), purchase-side variance of raw materials against the index, material content from a standard BOM, all ten
registers, the three print
formats, and the reversal on cancelling the dispatch and order. It creates users and
transactions: run it on a test site only.

See [DESIGN.md](DESIGN.md) for the design choices and what is left for the next phase.
