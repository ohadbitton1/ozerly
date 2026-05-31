package app.ozerly.feature.vault

/**
 * Presentation-layer models for the document detail screen.
 *
 * D-10: Card tab groups extracted fields by family.
 * D-11: Fields with confidence < 0.5 are "low confidence" and show "Check source" inline label.
 * PROC-04: Low-confidence field display is calm and non-alarming.
 */

/**
 * Field families for grouping extracted fields in the Card tab.
 * Required families: dates, amounts, parties, obligations,
 * coverage limits, policy numbers, renewal windows, serial numbers.
 * (02-UI-SPEC.md Document Detail section, 02-PLAN.md Task 1)
 */
enum class FieldFamily(val displayLabel: String) {
    DATES("Dates"),
    AMOUNTS("Amounts"),
    PARTIES("People / Policy holders"),
    PROVIDER("Provider"),
    IDENTIFIERS("Identifiers"),
    PRODUCT("Product"),
    PROPERTY("Property"),
    WARRANTY("Warranty"),
    OBLIGATIONS("Obligations"),
    COVERAGE_LIMITS("Coverage limits"),
    POLICY_NUMBERS("Policy numbers"),
    RENEWAL_WINDOWS("Renewal windows"),
    SERIAL_NUMBERS("Serial numbers"),
    OTHER("Other")
}

/**
 * Maps a raw backend field_name to its display family.
 *
 * Heuristic classification — backend may provide family hints in future phases.
 */
fun inferFieldFamily(fieldName: String): FieldFamily {
    val name = fieldName.lowercase()
    return when {
        name in setOf("invoice_number", "receipt_number", "purchase_order") -> FieldFamily.IDENTIFIERS
        name in setOf("product_name", "model_number") -> FieldFamily.PRODUCT
        name in setOf("property_address", "property_type", "delivery_address", "delivery_window", "parking_space", "storage_locker") -> FieldFamily.PROPERTY
        name.contains("warranty") -> FieldFamily.WARRANTY
        name.contains("provider") || name.contains("insurer") || name.contains("vendor") ||
            name.contains("seller") || name.contains("merchant") ||
            name.contains("manufacturer") || name.contains("installer") ||
            name.contains("service_contact") -> FieldFamily.PROVIDER
        name in setOf("landlord", "tenant", "customer", "approved_occupants", "witness") -> FieldFamily.PARTIES
        name.contains("date") || name.contains("start") && name.contains("end") ||
            name.contains("expir") || name.contains("issued") || name.contains("effective") -> FieldFamily.DATES
        name.contains("amount") || name.contains("rent") || name.contains("payment") ||
            name.contains("cost") || name.contains("fee") || name.contains("premium") ||
            name.contains("deductible") || name.contains("price") || name.contains("deposit") ||
            name.contains("fee") -> FieldFamily.AMOUNTS
        name.contains("party") || name.contains("parties") || name.contains("landlord") ||
            name.contains("tenant") || name.contains("insured") || name.contains("holder") ||
            name.contains("policy_holder") -> FieldFamily.PARTIES
        name.contains("obligation") || name.contains("term") || name.contains("condition") ||
            name.contains("clause") || name.contains("require") || name.contains("utilities") ||
            name.contains("pets") || name.contains("smoking") || name.contains("access") ||
            name.contains("termination") -> FieldFamily.OBLIGATIONS
        name.contains("coverage") || name.contains("limit") || name.contains("maximum") ||
            name.contains("liability") -> FieldFamily.COVERAGE_LIMITS
        name.contains("policy") || name.contains("policy_number") || name.contains("number") &&
            (name.contains("policy") || name.contains("account")) -> FieldFamily.POLICY_NUMBERS
        name.contains("renewal") || name.contains("renew") -> FieldFamily.RENEWAL_WINDOWS
        name.contains("serial") || name.contains("model") || name.contains("sku") ||
            name.contains("identifier") || name.contains("vin") -> FieldFamily.SERIAL_NUMBERS
        else -> FieldFamily.OTHER
    }
}

/**
 * A single extracted field from the Card tab.
 *
 * [isLowConfidence] is true when [confidenceScore] < 0.5, triggering "Check source" display (D-11).
 * Low-confidence fields use muted text and inline "Check source" label — no warning icon,
 * no red/amber color.
 */
data class ExtractedField(
    val fieldName: String,
    val fieldValue: String,
    val confidenceScore: Float,
    val family: FieldFamily
) {
    /** True when confidence < 0.5 — triggers muted + "Check source" display (D-11, PROC-04). */
    val isLowConfidence: Boolean get() = confidenceScore < 0.5f

    /** Human-readable field name: snake_case -> Title Case. */
    val displayName: String get() = readableFieldLabel(fieldName)
}

fun readableFieldLabel(fieldName: String): String {
    return when (fieldName.lowercase()) {
        "total_monthly_premium" -> "Total monthly premium"
        "payment_frequency" -> "Payment frequency"
        "policy_numbers" -> "Policy number"
        "parties" -> "Policy holder"
        "provider", "insurer" -> "Provider"
        "seller" -> "Seller"
        "customer" -> "Customer"
        "invoice_number" -> "Invoice no."
        "receipt_number" -> "Receipt no."
        "purchase_order" -> "Purchase order"
        "product_name" -> "Product"
        "model_number" -> "Model"
        "serial_numbers" -> "Serial"
        "warranty_term" -> "Warranty term"
        "warranty_start_date" -> "Warranty start date"
        "warranty_end_date" -> "Warranty end date"
        "delivery_address" -> "Delivery address"
        "delivery_window" -> "Delivery window"
        "installer" -> "Installer"
        "service_contact" -> "Service contact"
        "issue_date" -> "Issue date"
        "payment_date" -> "Payment date"
        "subtotal" -> "Subtotal"
        "promotional_discount" -> "Promotional discount"
        "taxable_amount" -> "Taxable amount"
        "sales_tax" -> "Sales tax"
        "total_amount_due" -> "Total amount due"
        "amount_paid" -> "Amount paid"
        "balance_due" -> "Balance due"
        "landlord" -> "Landlord"
        "tenant" -> "Tenant"
        "witness" -> "Witness"
        "property_address" -> "Property address"
        "property_type" -> "Property type"
        "lease_start_date" -> "Lease start"
        "lease_end_date" -> "Lease end"
        "monthly_rent" -> "Monthly rent"
        "security_deposit" -> "Security deposit"
        "payment_due_date" -> "Payment due date"
        "late_fee" -> "Late fee"
        "key_deposit" -> "Key deposit"
        "total_initial_payment" -> "Total initial payment"
        "approved_occupants" -> "Approved occupants"
        "utilities_responsibility" -> "Utilities"
        "pets_policy" -> "Pets"
        "smoking_policy" -> "Smoking"
        "access_terms" -> "Access"
        "early_termination_terms" -> "Early termination"
        "termination_terms" -> "Termination"
        "parking_space" -> "Parking space"
        "storage_locker" -> "Storage locker"
        else -> fieldName
            .replace('_', ' ')
            .split(' ')
            .joinToString(" ") { word ->
                word.replaceFirstChar { it.uppercaseChar() }
            }
    }
}

/**
 * Full document detail UI model for the detail screen.
 *
 * [extractedFields] is the list for the Card tab, grouped by [FieldFamily].
 * [originalFileUri] is the signed URL or local file URI for the Original tab.
 * [originalFileName] is the file name displayed in the Original tab.
 * [pageCount] is the number of pages; null for images, positive integer for PDFs.
 */
data class DocumentDetailUiModel(
    val documentId: String,
    val displayName: String,
    val documentCategory: String,
    val processingStatus: String,
    val extractedFields: List<ExtractedField> = emptyList(),
    val originalFileUri: String? = null,
    val originalFileName: String = "",
    val contentType: String? = null,
    val fileExtension: String? = null,
    val noFieldsReason: String? = null,
    val chunkCount: Int = 0,
    val textAvailable: Boolean = false,
    val pageCount: Int? = null,
    val pageTexts: Map<Int, String> = emptyMap()
) {
    /** Fields grouped by family for the Card tab layout. */
    val fieldsByFamily: Map<FieldFamily, List<ExtractedField>>
        get() = displayFields.groupBy { it.family }
            .filter { it.value.isNotEmpty() }

    /** True when there are any extracted fields to show in Card tab. */
    val hasExtractedFields: Boolean get() = extractedFields.isNotEmpty()

    /** True when processing found searchable text/chunks even without structured Card fields. */
    val canAskFromText: Boolean get() = textAvailable || chunkCount > 0

    private val displayFields: List<ExtractedField>
        get() {
            val names = extractedFields.map { it.fieldName.lowercase() }.toSet()
            val hasTypedDates = names.any { it.endsWith("_date") || it == "delivery_window" || it == "valid_from" }
            val hasTypedAmounts = names.any {
                it in setOf(
                    "subtotal",
                    "promotional_discount",
                    "taxable_amount",
                    "sales_tax",
                    "total_amount_due",
                    "amount_paid",
                    "balance_due",
                    "monthly_rent",
                    "security_deposit",
                    "late_fee",
                    "key_deposit",
                    "total_initial_payment",
                    "total_monthly_premium",
                    "deductible",
                    "co_payment",
                )
            }
            return extractedFields.filterNot { field ->
                val name = field.fieldName.lowercase()
                (name == "dates" && hasTypedDates) || (name == "amounts" && hasTypedAmounts)
            }
        }
}
