# CartonLoop Phase 1 catalogue reference

## Data model

| SQLite table | Key and purpose |
| --- | --- |
| `products` | `sku` identifies a catalogue product and its physical and handling attributes. |
| `cartons` | `sku` identifies a carton type, recovered lot, or individual recovered asset. Use one distinct SKU per individual asset. |
| `orders` | `order_id` identifies a single shipment. Enter separate orders for unrelated shipments. |
| `order_lines` | `order_id` and `product_sku` identify a product line. The line records quantity and display position. |

Dimensions are whole millimetres and weights are whole grams. All prices are Indian rupees stored as integer paise. For example, ₹13.00 is `1300`. Quantities, dimensions, and weight limits must meet the field minimums, with a maximum integer value of 2,147,483,647. Identifiers are case-sensitive and use 1–64 letters, digits, underscores, or hyphens, starting with a letter or digit.

Product rotations describe which nominal dimensions align with the packing axes. `LWH` is the listed orientation and `WLH` swaps length and width while retaining the height axis. Clearance is an explicit distance per face in millimetres. When handling flags are unspecified, products are conservatively marked fragile and non-stackable. A missing top-load or carton material mass stays unknown. Enter handling and compatibility notes as free text. They are stored for the operator and have no automated compatibility evaluation in Phase 1.

Carton records carry both internal fit and external shipping dimensions. `tare_g` is the empty carton weight and `max_payload_g` is the content weight limit. Enter `material_mass_g` only if known. Approved cartons must have passed inspection. Individually identified recovered assets carry zero or one unit of stock. Preparation cost is zero for new cartons.

## REST API

Interactive schemas are available at `http://127.0.0.1:8000/docs`, with the OpenAPI document at `/openapi.json`.

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/api/health` | Check the API and read from the initialized SQLite database. |
| GET | `/api/overview` | Count product records, carton records, and orders in SQLite. |
| GET, POST | `/api/products`, `/api/cartons`, `/api/orders` | List or create records. |
| GET, PUT, DELETE | `/api/products/{sku}`, `/api/cartons/{sku}`, `/api/orders/{order_id}` | Read, fully replace, or delete an identified record. |
| POST | `/api/imports/products`, `/api/imports/cartons`, `/api/imports/orders` | Import UTF-8 CSV as a raw `text/csv` request body. |

POST returns 201 for created records and DELETE returns 204 on success. PUT includes the original identifier and the full replacement record. Products referenced by an order return 409 on deletion. Deleting an order removes its lines in the same transaction. Validation errors include a field and message under `detail`, plus the row number for CSV errors when available. Orders use JSON with an identifier and a list of product lines.

```json
{
  "order_id": "EXAMPLE-001",
  "lines": [
    {"product_sku": "DEMO-NOTEBOOK", "quantity": 1},
    {"product_sku": "DEMO-TEA", "quantity": 2}
  ]
}
```

## CSV schemas

Use comma-separated UTF-8 with a header, with or without a BOM. Column order is flexible and names must match the schema. Use CSV quoting for fields containing commas, line breaks, or quotes. Use whole decimal numbers without units or thousands separators and use `true` or `false` for booleans, case insensitive. Blank optional fields use their validation defaults or remain unknown. Unknown and repeated headers are rejected.

| Resource | Required columns | Optional columns | Example |
| --- | --- | --- | --- |
| Products | `sku,name,length_mm,width_mm,height_mm,mass_g,rotations,clearance_mm` | `fragile,stackable,max_top_load_g,handling_notes` | [products.csv](../data/fixtures/products.csv) |
| Cartons | `sku,name,internal_length_mm,internal_width_mm,internal_height_mm,external_length_mm,external_width_mm,external_height_mm,tare_g,max_payload_g,material,unit_cost_minor,stock,kind,condition` | `material_mass_g,preparation_cost_minor,inspection,approval,individual_asset,compatibility_notes` | [cartons.csv](../data/fixtures/cartons.csv) |
| Orders | `order_id,product_sku,quantity` | None | [orders.csv](../data/fixtures/orders.csv) |

- Product rotations are pipe-separated from `LWH`, `LHW`, `WLH`, `WHL`, `HLW`, and `HWL`. For example, `LWH|WLH` allows two orientations.
- Carton `kind` is `new` or `recovered`. Inspection is `uninspected` by default, `passed`, or `failed`. Approval is `pending` by default, `approved`, or `rejected`. Individual asset tracking is off by default and preparation cost defaults to zero.
- Order CSV rows carry one line each. Rows with the same new order ID are grouped, even when nonconsecutive, in their original line order. Repeated product SKUs within that order are rejected. Product SKUs must already exist, so import products before orders.
- An import only creates records. An identifier already present in the database, a duplicate in the file, or any invalid row fails the entire import. The API returns up to 50 row and field errors per response. Files are limited to 1 MiB and 1,000 data rows. Source row numbers include the header and refer to the first physical line of each record.

Example import sequence for a fresh local database while the API is running.

```bash
for resource in products cartons orders; do
  curl --fail-with-body -sS \
    -H 'Content-Type: text/csv' \
    --data-binary "@data/fixtures/${resource}.csv" \
    "http://127.0.0.1:8000/api/imports/${resource}" || break
done
curl --fail-with-body -sS http://127.0.0.1:8000/api/overview
curl --fail-with-body -sS http://127.0.0.1:8000/api/orders/DEMO-002
```

## Synthetic demonstration assumptions

The three fixture CSV files are the complete source for the demo dimensions, masses, stock counts, material descriptions, costs, and handling notes. All values are hypothetical and the orders carry no real customer data. Use them only for functional demonstrations.

- The dataset includes four products, six carton records, and four orders. The mug and glass dispenser are fragile and non-stackable and have restricted rotations and clearance. The second order has two products.
- The named material is assumed corrugated board. Material mass is recorded for the new carton examples and left unknown for the recovered assets. All unit and preparation cost assumptions are in paise.
- `DEMO-003` requests an upright mug with a 145 × 120 × 135 mm clearance envelope. Both a small new carton and the approved recovered unit have adequate internal dimensions. `DEMO-004` requests an upright dispenser with a 190 × 155 × 140 mm envelope. The approved recovered unit is the only demo carton with adequate internal dimensions and approval. That carton has stock of one, and its assumed unit and preparation cost total 850 paise versus 1,100 paise for the small new carton. These inputs let a later benchmark test whether a strategy preserves the recovered carton for the more constrained order.
- `seed-demo` creates only missing fixture records and leaves identical ones in place. If any matching identifier has different data, the seed transaction fails and preserves existing records. Use a separate database by default or specify an explicit target with `--db`.
