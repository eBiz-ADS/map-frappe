import frappe
import json
from datetime import datetime, date
import calendar
import re

def normalize_date(date_str: str) -> str:
    """
    Convert 'MM-DD-YYYY' to 'YYYY-MM-DD'.
    If the string is already in 'YYYY-MM-DD', returns it unchanged.
    """
    parts = date_str.strip().split("%")
    parts = parts[1].strip().split("-")
    if len(parts) == 3:
        # Check if first part is length 2 (MM), last part is length 4 (YYYY)
        if len(parts[0]) == 2 and len(parts[2]) == 4:
            mm, dd, yyyy = parts
            return f"{yyyy}-{mm}-{dd}"
    return date_str  # return unchanged if not matching

MEMBERSHIP_KEYWORDS = {
    "HONORARY": [
        "HONORARY CERT",
        "HM CERT",
        "HON CERT",
        "HONORARY MEMBER",
    ],
    "PLURAL": [
        "DUAL",
        "PLURAL",
    ],
    "CHARTER": [
        "CHARTER",
    ],
    "AFFILIATED": [
        "AFFILIATED",
    ],
}

# Determines which type takes priority when multiple types match.
MEMBERSHIP_PRIORITY = [
    "HONORARY",
    "PLURAL",
    "CHARTER",
    "AFFILIATED",
]

# Which service-record types should qualify a member for this lodge's results?
SERVICE_RECORD_ELIGIBILITY_TYPES = [
    "HONORARY",
]

def build_keyword_condition(column, keywords):
    if not keywords:
        return "1 = 0", []

    conditions = [
        f"UPPER(COALESCE({column}, '')) LIKE %s"
        for _ in keywords
    ]

    params = [
        f"%{keyword.upper()}%"
        for keyword in keywords
    ]

    return f"({' OR '.join(conditions)})", params


def build_membership_type_sql():
    cases = []
    params = []

    for membership_type in MEMBERSHIP_PRIORITY:
        keywords = MEMBERSHIP_KEYWORDS[membership_type]

        lodge_condition, lodge_params = build_keyword_condition(
            "l.lodge_type",
            keywords,
        )

        service_condition, service_params = build_keyword_condition(
            "msr.record_value",
            keywords,
        )

        cases.append(f"""
            WHEN (
                EXISTS (
                    SELECT 1
                    FROM `tabLodges` l
                    WHERE l.parent = `tabMembers`.name
                    AND l.lodge_no = %s
                    AND {lodge_condition}
                )
                OR EXISTS (
                    SELECT 1
                    FROM `tabMasonic Service Records` msr
                    WHERE msr.parent = `tabMembers`.name
                    AND msr.lodge_no = %s
                    AND {service_condition}
                )
            )
            THEN '{membership_type}'
        """)

        params.extend([
            None,
            *lodge_params,
            None,
            *service_params,
        ])

    sql = f"""
        CASE
            {' '.join(cases)}
            WHEN `tabMembers`.lodge = %s THEN 'REGULAR'
            ELSE NULL
        END
    """

    # Parameter for the final primary-lodge comparison
    params.append(None)

    return sql, params

membership_type_sql, membership_type_template_params = (
    build_membership_type_sql()
)

def get_membership_type_params(lodge_no):
    return [
        lodge_no if value is None else value
        for value in membership_type_template_params
    ]
    
@frappe.whitelist()
def search_members(
    filters: str = "[]",
    search: str = "",
    limit: int = None,
    limit_start: int = 0,
    order_by: str = None,
):

    # old_membership_type_sql = """
    #     CASE
    #         WHEN (
    #             EXISTS (
    #                 SELECT 1
    #                 FROM `tabLodges` l
    #                 WHERE l.parent = `tabMembers`.name
    #                 AND l.lodge_no = %s
    #                 AND (
    #                     UPPER(l.lodge_type) LIKE '%%HONORARY CERT%%'
    #                     OR UPPER(l.lodge_type) LIKE '%%HM CERT%%'
    #                     OR UPPER(l.lodge_type) LIKE '%%HON CERT%%'
    #                 )
    #             )
    #             OR EXISTS (
    #                 SELECT 1
    #                 FROM `tabMasonic Service Records` msr
    #                 WHERE msr.parent = `tabMembers`.name
    #                 AND msr.lodge_no = %s
    #                 AND (
    #                     UPPER(msr.record_value) LIKE '%%HONORARY CERT%%'
    #                     OR UPPER(msr.record_value) LIKE '%%HM CERT%%'
    #                     OR UPPER(msr.record_value) LIKE '%%HON CERT%%'
    #                 )
    #             )
    #         ) THEN 'HONORARY'

    #         WHEN (
    #             EXISTS (
    #                 SELECT 1
    #                 FROM `tabLodges` l
    #                 WHERE l.parent = `tabMembers`.name
    #                 AND l.lodge_no = %s
    #                 AND UPPER(l.lodge_type) LIKE '%%DUAL%%'
    #             )
    #             OR EXISTS (
    #                 SELECT 1
    #                 FROM `tabMasonic Service Records` msr
    #                 WHERE msr.parent = `tabMembers`.name
    #                 AND msr.lodge_no = %s
    #                 AND UPPER(msr.record_value) LIKE '%%DUAL%%'
    #             )
    #         ) THEN 'PLURAL'

    #         WHEN (
    #             EXISTS (
    #                 SELECT 1
    #                 FROM `tabLodges` l
    #                 WHERE l.parent = `tabMembers`.name
    #                 AND l.lodge_no = %s
    #                 AND UPPER(l.lodge_type) LIKE '%%CHARTER%%'
    #             )
    #             OR EXISTS (
    #                 SELECT 1
    #                 FROM `tabMasonic Service Records` msr
    #                 WHERE msr.parent = `tabMembers`.name
    #                 AND msr.lodge_no = %s
    #                 AND UPPER(msr.record_value) LIKE '%%CHARTER%%'
    #             )
    #         ) THEN 'CHARTER'

    #         WHEN (
    #             EXISTS (
    #                 SELECT 1
    #                 FROM `tabLodges` l
    #                 WHERE l.parent = `tabMembers`.name
    #                 AND l.lodge_no = %s
    #                 AND UPPER(l.lodge_type) LIKE '%%AFFILIATED%%'
    #             )
    #             OR EXISTS (
    #                 SELECT 1
    #                 FROM `tabMasonic Service Records` msr
    #                 WHERE msr.parent = `tabMembers`.name
    #                 AND msr.lodge_no = %s
    #                 AND UPPER(msr.record_value) LIKE '%%AFFILIATED%%'
    #             )
    #         ) THEN 'AFFILIATED'

    #         ELSE 'REGULAR'
    #     END
    # """
    
    # if not order_by:
    #     order_by_sql = """
    #         CASE
    #             WHEN `overall_status` = 'ACTIVE' THEN 0
    #             ELSE 1
    #         END,
    #         `last_name` ASC,
    #         `first_name` ASC
    #     """
    # else:
    #     allowed_sort_fields = {
    #         "last_name": "`last_name`",
    #         "first_name": "`first_name`",
    #         "full_name": "`full_name`",
    #         "overall_status": "`overall_status`",
    #         "membership_type": membership_type_sql,
    #         "masonic_years": """
    #             TIMESTAMPDIFF(YEAR, `date_raised`, CURDATE())
    #         """,
    #     }
    #     # Example: "last_name asc"
    #     parts = order_by.strip().split()

    #     field = parts[0]
    #     direction = parts[1].upper() if len(parts) > 1 else "ASC"

    #     if field not in allowed_sort_fields:
    #         frappe.throw("Invalid sort field")

    #     if direction not in {"ASC", "DESC"}:
    #         frappe.throw("Invalid sort direction")

    #     order_by_sql = f"{allowed_sort_fields[field]} {direction}"

    # ============================================================
    # LOAD FILTERS
    # ============================================================

    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    if not isinstance(filters_list, list):
        filters_list = []


    target_lodge_no = next(
        (
            f[2]
            for f in filters_list
            if isinstance(f, list)
            and len(f) >= 5
            and str(f[0]).lower().strip() == "other_lodge_no"
            and str(f[1]).upper().strip() == "="
            and f[4] == "lodge_membership"
        ),
        None,
    )

    order_by_params = []

    if not order_by:
        order_by_sql = """
            CASE
                WHEN `overall_status` = 'ACTIVE' THEN 0
                ELSE 1
            END,
            `last_name` ASC,
            `first_name` ASC
        """
    else:
        allowed_sort_fields = {
            "last_name": "`last_name`",
            "first_name": "`first_name`",
            "full_name": "`full_name`",
            "overall_status": "`overall_status`",
            "masonic_years": """
                TIMESTAMPDIFF(YEAR, `date_raised`, CURDATE())
            """,
        }

        parts = order_by.strip().split()

        field = parts[0].lower()
        direction = parts[1].upper() if len(parts) > 1 else "ASC"

        if direction not in {"ASC", "DESC"}:
            frappe.throw("Invalid sort direction")

        if field == "membership_type":

            if not target_lodge_no:
                frappe.throw(
                    "Sorting membership_type requires an other_lodge_no filter"
                )

            order_by_sql = f"""
                {membership_type_sql} {direction},
                `last_name` ASC,
                `first_name` ASC
            """

            order_by_params = get_membership_type_params(target_lodge_no)

        elif field in allowed_sort_fields:

            order_by_sql = allowed_sort_fields[field]

        else:
            frappe.throw("Invalid sort field")

    where_clauses = []
    params = []

    # ============================================================
    # ALLOWED SQL OPERATORS
    # ============================================================

    allowed_operators = {
        "=",
        "!=",
        "<>",
        "<",
        "<=",
        ">",
        ">=",
        "LIKE",
        "NOT LIKE",
        "IN",
        "NOT IN",
        "IS",
        "IS NOT",
    }

    # ============================================================
    # CHILD TABLE FIELD MAP
    # ============================================================

    child_field_map = {
        # Payment
        "or_number": ("tabPayment", "or_number"),
        "year": ("tabPayment", "year"),
        "amount": ("tabPayment", "amount"),
        "date_of_payment": ("tabPayment", "date_of_payment"),

        # Activities
        "activities_date": ("tabActivities", "date"),
        "activities_type": ("tabActivities", "type"),
        "activities_action": ("tabActivities", "action"),
        "activities_notes": ("tabActivities", "notes"),

        # Other Lodges
        "other_lodge_no": ("tabLodges", "lodge_no"),
        "other_lodge_name": ("tabLodges", "lodge_name"),
        "other_lodge_type": ("tabLodges", "lodge_type"),
        "other_lodge_status": ("tabLodges", "status"),
    }

    # ============================================================
    # DATE FIELDS
    # ============================================================

    date_fields = {
        "date_raised",
        "date_passed",
        "date_initiated",
    }

    child_date_fields = {
        "activities_date",
        "date_of_payment",
    }

    calculated_fields = {
        "masonic_years": """
            TIMESTAMPDIFF(YEAR, `date_raised`, CURDATE())
        """
    }

    def build_keyword_condition(column, keywords):
        if not keywords:
            return "1 = 0", []

        conditions = [
            f"UPPER(COALESCE({column}, '')) LIKE %s"
            for _ in keywords
        ]

        params = [f"%{keyword.upper()}%" for keyword in keywords]

        return f"({' OR '.join(conditions)})", params

    # ============================================================
    # BUILD VALUE CONDITION
    # ============================================================

    def build_condition(column_sql, condition, value, *field_params):
        condition_upper = str(condition).upper().strip()

        if condition_upper not in allowed_operators:
            raise ValueError(
                f"Unsupported filter operator: {condition}"
            )

        # -----------------------------------------
        # IN / NOT IN
        # -----------------------------------------
        if condition_upper in {"IN", "NOT IN"}:

            if isinstance(value, list):

                if not value:
                    return None, []

                placeholders = ", ".join(["%s"] * len(value))

                return (
                    f"{column_sql} {condition_upper} ({placeholders})",
                    list(field_params) + value
                )

            return (
                f"{column_sql} {condition_upper} (%s)",
                list(field_params) + [value]
            )


        # -----------------------------------------
        # IS / IS NOT
        # -----------------------------------------

        if condition_upper in {"IS", "IS NOT"}:

            return (
                f"{column_sql} {condition_upper} {value}",
                list(field_params)
            )

        # -----------------------------------------
        # NORMAL
        # -----------------------------------------

        return (
            f"{column_sql} {condition} %s",
            list(field_params) + [value]
        )

    # ============================================================
    # BUILD MEMBERSHIP TYPE CONDITION
    # ============================================================

    def build_membership_type_condition(condition, value, lodge_no):
        return build_condition(
            membership_type_sql,
            condition,
            value,
            *get_membership_type_params(lodge_no),
        )
    # ============================================================
    # BUILD CHILD CONDITION
    # ============================================================

    def build_child_condition(field, condition, value):
        normalized_field = field.lower().strip()

        child_table, child_col = child_field_map[
            normalized_field
        ]

        # Date normalization
        if normalized_field in child_date_fields:
            value = normalize_date(str(value))

        column_sql = (
            f"DATE(`{child_col}`)"
            if normalized_field in child_date_fields
            else f"`{child_col}`"
        )

        condition_sql, condition_params = build_condition(
            column_sql,
            condition,
            value
        )

        if not condition_sql:
            return None, []

        sql = f"""
            EXISTS (
                SELECT 1
                FROM `{child_table}`
                WHERE `{child_table}`.parent = `tabMembers`.name
                AND {condition_sql}
            )
        """

        return sql, condition_params

    # ============================================================
    # BUILD PARENT CONDITION
    # ============================================================

    def build_parent_condition(field, condition, value, lodge_no=None):
        normalized_field = field.lower().strip()

        # Membership type
        if normalized_field == "membership_type":
            if not lodge_no:
                return None, []

            return build_membership_type_condition(
                condition,
                value,
                lodge_no
            )
        # Special inactive handling
        if (
            normalized_field == "overall_status"
            and str(value).strip().lower() == "%inactive%"
        ):
            inactive_statuses = [
                "SNPD",
                "DIED",
                "EXPELLED",
                "DROPPED",
            ]

            placeholders = ", ".join(["%s"] * len(inactive_statuses))

            return (
                f"`overall_status` IN ({placeholders})",
                inactive_statuses,
            )

        # # Calculated membership type
        # if normalized_field == "membership_type":
        #     return build_condition(
        #         membership_type_sql,
        #         condition,
        #         value
        # )

        # Calculated fields
        if normalized_field in calculated_fields:
            return build_condition(
                calculated_fields[normalized_field],
                condition,
                value
            )
        

        # Date fields
        if normalized_field in date_fields:
            value = normalize_date(str(value))

            return build_condition(
                f"DATE(`{field}`)",
                condition,
                value
            )

        return build_condition(
            f"`{field}`",
            condition,
            value
        )

    # ============================================================
    # SEPARATE NORMAL FILTERS AND GROUPS
    # ============================================================

    normal_filters = []
    groups = {}

    for f in filters_list:

        if not isinstance(f, list) or len(f) < 3:
            continue

        field = f[0]
        condition = f[1]
        value = f[2]

        operator = (
            str(f[3]).upper().strip()
            if len(f) >= 4
            else "AND"
        )

        group_name = (
            str(f[4]).strip()
            if len(f) >= 5 and f[4]
            else None
        )

        if operator not in {"AND", "OR"}:
            operator = "AND"

        filter_item = {
            "field": field,
            "condition": condition,
            "value": value,
            "operator": operator,
        }

        if group_name:
            groups.setdefault(
                group_name,
                []
            ).append(filter_item)
        else:
            normal_filters.append(filter_item)

    # ============================================================
    # PROCESS NORMAL FILTERS
    # ============================================================

    for item in normal_filters:

        field = item["field"]
        condition = item["condition"]
        value = item["value"]

        normalized_field = field.lower().strip()

        # -----------------------------------------
        # CHILD TABLE
        # -----------------------------------------

        if normalized_field in child_field_map:

            sql, sql_params = build_child_condition(
                field,
                condition,
                value
            )

            if sql:
                where_clauses.append(sql)
                params.extend(sql_params)

            continue

        # -----------------------------------------
        # PARENT TABLE
        # -----------------------------------------

        sql, sql_params = build_parent_condition(
            field,
            condition,
            value
        )

        if sql:
            where_clauses.append(sql)
            params.extend(sql_params)

    # ============================================================
    # DETECT EXPLICIT MEMBERSHIP TYPE FILTER
    # ============================================================

    other_lodge_type_filters = [
        f for f in filters_list
        if isinstance(f, list)
        and len(f) >= 3
        and str(f[0]).lower().strip() == "other_lodge_type"
        and str(f[1]).upper().strip() == "IN"
    ]

    # The first filter is the default allowed membership types.
    # A second filter means the user explicitly selected a type.
    has_explicit_membership_filter = len(other_lodge_type_filters) > 1

    selected_membership_values = []

    if has_explicit_membership_filter:
        selected_value = other_lodge_type_filters[-1][2]

        selected_membership_values = (
            selected_value
            if isinstance(selected_value, list)
            else [selected_value]
        )

    # Determine whether HONORARY service records should qualify.
    include_honorary_service_records = (
        not has_explicit_membership_filter
        or any(
            (
                "HONORARY" in str(value).upper()
                or str(value).upper().strip() in {
                    "HM CERT",
                    "HON CERT",
                }
            )
            for value in selected_membership_values
        )
    )

    # ============================================================
    # PROCESS GROUPS
    #
    # Example:
    #
    # lodge = X
    # OR
    # other_lodge_no = X
    # AND
    # other_lodge_type LIKE Y
    #
    # becomes:
    #
    # (
    #     lodge = X
    #     OR
    #     EXISTS (
    #         SELECT ...
    #         FROM tabLodges
    #         WHERE ...
    #         AND lodge_no = X
    #         AND lodge_type LIKE Y
    #     )
    # )
    # ============================================================

    for group_name, group_filters in groups.items():

        parent_filters = []
        child_filters_by_table = {}

        other_lodge_no = next(
            (
                item["value"]
                for item in group_filters
                if item["field"].lower().strip() == "other_lodge_no"
                and str(item["condition"]).upper().strip() == "="
            ),
            None,
        )
        # -----------------------------------------
        # Separate parent and child filters
        # -----------------------------------------

        membership_type_filters = []
        for item in group_filters:
            field = item["field"]
            normalized_field = field.lower().strip()

            # Membership type is calculated, not a direct child-table field.
            if normalized_field == "other_lodge_type":
                membership_type_filters.append(item)
                continue

            if normalized_field in child_field_map:

                child_table, child_col = child_field_map[
                    normalized_field
                ]

                child_filters_by_table.setdefault(
                    child_table,
                    []
                ).append({
                    **item,
                    "child_col": child_col,
                })

            else:
                parent_filters.append(item)

        group_parts = []
        group_params = []

        # -----------------------------------------
        # Parent conditions
        # -----------------------------------------

        for item in parent_filters:

            sql, sql_params = build_parent_condition(
                item["field"],
                item["condition"],
                item["value"],
                other_lodge_no
            )

            if sql:
                group_parts.append(sql)
                group_params.extend(sql_params)

        # -----------------------------------------
        # Child conditions
        #
        # Each child table gets its own EXISTS.
        # -----------------------------------------

        for child_table, child_filters in (
            child_filters_by_table.items()
        ):

            child_conditions = []
            child_params = []

            for item in child_filters:

                normalized_field = (
                    item["field"].lower().strip()
                )

                child_col = item["child_col"]
                condition = str(item["condition"]).upper().strip()
                value = item["value"]

                # -----------------------------------------
                # Date normalization
                # -----------------------------------------

                if normalized_field in child_date_fields:
                    value = normalize_date(str(value))

                column_sql = (
                    f"DATE(`{child_col}`)"
                    if normalized_field in child_date_fields
                    else f"`{child_col}`"
                )

                # -----------------------------------------
                # IN / NOT IN
                # -----------------------------------------

                if condition in {"IN", "NOT IN"}:

                    if normalized_field == "other_lodge_type" and isinstance(value, list):

                        if not value:
                            continue

                        like_conditions = []

                        for item_value in value:
                            like_conditions.append(
                                f"{column_sql} LIKE %s"
                            )

                            child_params.append(
                                f"%{item_value}%"
                            )

                        operator = "OR" if condition == "IN" else "AND"

                        child_conditions.append(
                            f"({' {} '.format(operator).join(like_conditions)})"
                        )

                    elif isinstance(value, list):

                        if not value:
                            continue

                        placeholders = ", ".join(
                            ["%s"] * len(value)
                        )

                        child_conditions.append(
                            f"{column_sql} {condition} ({placeholders})"
                        )

                        child_params.extend(value)

                    else:

                        child_conditions.append(
                            f"{column_sql} {condition} (%s)"
                        )

                        child_params.append(value)
                # -----------------------------------------
                # Normal condition
                # -----------------------------------------

                else:

                    child_conditions.append(
                        f"{column_sql} {condition} %s"
                    )

                    child_params.append(value)
                    
            if child_conditions:

                child_exists = f"""
                    EXISTS (
                        SELECT 1
                        FROM `{child_table}`
                        WHERE `{child_table}`.parent =
                              `tabMembers`.name
                        AND {" AND ".join(child_conditions)}
                    )
                """

                group_parts.append(
                    child_exists
                )

                group_params.extend(
                    child_params
                )

        # -----------------------------------------
        # Include members with matching HONORARY
        # Masonic Service Records
        # -----------------------------------------

        if (
            other_lodge_no is not None
            and include_honorary_service_records
        ):

            eligibility_keywords = [
                keyword
                for membership_type in SERVICE_RECORD_ELIGIBILITY_TYPES
                for keyword in MEMBERSHIP_KEYWORDS[membership_type]
            ]

            service_condition, service_params = build_keyword_condition(
                "msr.record_value",
                eligibility_keywords,
            )

            service_exists = f"""
                EXISTS (
                    SELECT 1
                    FROM `tabMasonic Service Records` msr
                    WHERE msr.parent = `tabMembers`.name
                    AND msr.lodge_no = %s
                    AND {service_condition}
                )
            """

            group_parts.append(service_exists)

            group_params.extend([
                other_lodge_no,
                *service_params,
            ])

        # -----------------------------------------
        # Combine group
        #
        # Parent filters are OR'd with child EXISTS.
        # Child filters belonging to the same table
        # are AND'd together.
        # -----------------------------------------

        if group_parts:

            group_sql = (
                "("
                + " OR ".join(group_parts)
                + ")"
            )

            where_clauses.append(group_sql)
            params.extend(group_params)

    for item in membership_type_filters:

        if not target_lodge_no:
            frappe.throw(
                "Filtering membership type requires an other_lodge_no filter"
            )

        sql, sql_params = build_membership_type_condition(
            item["condition"],
            item["value"],
            target_lodge_no,
        )

        if sql:
            where_clauses.append(sql)
            params.extend(sql_params)
    # ============================================================
    # SEARCH
    # ============================================================

    if search:

        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"

        search_parts = [
            "LOWER(`full_name`) LIKE %s",
            "LOWER(`position`) LIKE %s",
            "LOWER(`overall_status`) LIKE %s",
            """
            CAST(
                TIMESTAMPDIFF(
                    YEAR,
                    `date_raised`,
                    CURDATE()
                ) AS CHAR
            ) LIKE %s
            """,
        ]

        where_clauses.append(
            "("
            + " OR ".join(search_parts)
            + ")"
        )

        params.extend(
            [search_param] * 4
        )

    # ============================================================
    # FINAL WHERE
    # ============================================================

    where_sql = (
        " AND ".join(where_clauses)
        if where_clauses
        else "1=1"
    )

    # ============================================================
    # COUNT MODE
    # ============================================================

    if not limit:

        count_result = frappe.db.sql(
            f"""
            SELECT COUNT(DISTINCT `tabMembers`.name) AS total
            FROM `tabMembers`
            WHERE {where_sql}
            """,
            params,
            as_dict=True,
        )

        total_count = (
            count_result[0]["total"]
            if count_result
            else 0
        )

        return {
            "count": total_count
        }
       
    # ============================================================
    # DATA
    # ============================================================
    
    if limit is None:
        data = frappe.db.sql(
            f"""
            SELECT *
            FROM `tabMembers`
            WHERE {where_sql}
            ORDER BY {order_by_sql}
            """,
            params + order_by_params,
            as_dict=True,
        )

    else:

        data = frappe.db.sql(
            f"""
            SELECT 
                *,
                TIMESTAMPDIFF(
                    YEAR,
                    `date_raised`,
                    CURDATE()
                ) AS `masonic_years`
            FROM `tabMembers`
            WHERE {where_sql}
            ORDER BY {order_by_sql}
            LIMIT %s OFFSET %s
            """,
            params + order_by_params + [
                int(limit),
                int(limit_start or 0),
            ],
            as_dict=True,
        )

    # ============================================================
    # FETCH CHILD DATA
    # ============================================================

    if data:

        names = [
            row["name"]
            for row in data
        ]

        placeholders = ", ".join(
            ["%s"] * len(names)
        )

        # -----------------------------------------
        # Masonic Service Records
        # -----------------------------------------

        records = frappe.db.sql(
            f"""
            SELECT
                parent,
                record_type,
                record_value,
                lodge_no,
                lodge_name,
                date_encoded,
                additional_info,
                date_official,
                record,
                record_encoder
            FROM `tabMasonic Service Records`
            WHERE parent IN ({placeholders})
            ORDER BY creation ASC
            """,
            names,
            as_dict=True,
        )

        records_map = {}

        for record in records:
            records_map.setdefault(
                record["parent"],
                []
            ).append(record)

        for row in data:
            row["masonic_service_records"] = (
                records_map.get(
                    row["name"],
                    []
                )
            )

        # -----------------------------------------
        # Other Lodges + Matching Type
        # -----------------------------------------

        lodges = frappe.db.sql(
            f"""
            SELECT
                parent,
                lodge_name,
                lodge_no,
                lodge_type,
                lodge_date,
                status
            FROM `tabLodges`
            WHERE parent IN ({placeholders})
            ORDER BY creation ASC
            """,
            names,
            as_dict=True,
        )

        lodges_map = {}

        for lodge in lodges:
            lodges_map.setdefault(lodge["parent"], []).append(lodge)

        # Extract the lodge membership filter
        membership_filters = [
            f for f in filters_list
            if isinstance(f, list)
            and len(f) >= 5
            and f[4] == "lodge_membership"
        ]

        allowed_lodge_types = []

        for f in membership_filters:
            if str(f[0]).lower().strip() == "other_lodge_type":
                if str(f[1]).upper() == "IN":
                    allowed_lodge_types.extend(
                        f[2] if isinstance(f[2], list) else [f[2]]
                    )

        for row in data:
            member_lodges = lodges_map.get(row["name"], [])
            row["lodges"] = member_lodges

            # Determine membership type from both tables
            # Determine membership type for the specific lodge

            matching_lodges = [
                lodge
                for lodge in member_lodges
                if str(lodge.get("lodge_no")) == str(target_lodge_no)
            ]

            matching_records = [
                record
                for record in records_map.get(row["name"], [])
                if str(record.get("lodge_no")) == str(target_lodge_no)
            ]

            lodge_types = [
                (lodge.get("lodge_type") or "").upper()
                for lodge in matching_lodges
            ]

            service_record_values = [
                (record.get("record_value") or "").upper()
                for record in matching_records
            ]

            all_membership_values = lodge_types + service_record_values

            membership_type = None

            # Special membership types take priority.
            for candidate_type in MEMBERSHIP_PRIORITY:

                keywords = MEMBERSHIP_KEYWORDS[candidate_type]

                if any(
                    keyword in value
                    for value in all_membership_values
                    for keyword in keywords
                ):
                    membership_type = candidate_type
                    break

            # REGULAR only applies when the member's primary lodge
            # matches the target lodge and no special type was found.
            if (
                membership_type is None
                and target_lodge_no is not None
                and str(row.get("lodge")) == str(target_lodge_no)
            ):
                membership_type = "REGULAR"

            row["membership_type"] = membership_type
            
        # -----------------------------------------
        # Meeting and Attendance
        # -----------------------------------------

        attendances = frappe.db.sql(
            f"""
            SELECT
                parent,
                meeting_title,
                meeting_date,
                lodge_name,
                lodge_no,
                attendance,
                action
            FROM `tabMeeting and Attendance`
            WHERE parent IN ({placeholders})
            ORDER BY creation ASC
            """,
            names,
            as_dict=True,
        )

        attendances_map = {}

        for attendance in attendances:
            attendances_map.setdefault(
                attendance["parent"],
                []
            ).append(attendance)

        for row in data:
            row["meeting_and_attendance"] = (
                attendances_map.get(
                    row["name"],
                    []
                )
            )

    # ============================================================
    # RETURN
    # ============================================================

    return {
        "data": data,
    }

@frappe.whitelist()
def search_petitioners(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "full_name asc"):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Child Table Field Mapping
    # -------------------------------
    child_field_map = {
        # Payment child table fields
        "or_number": ("tabPayment", "or_number"),
        "year": ("tabPayment", "year"),
        "amount": ("tabPayment", "amount"),
        "date_of_payment": ("tabPayment", "date_of_payment"),

        # Activities child table fields
        # (activities_date → date, etc.)
        "activities_date": ("tabActivities", "date"),
        "activities_type": ("tabActivities", "type"),
        "activities_action": ("tabActivities", "action"),
        "activities_notes": ("tabActivities", "notes"),
    }

    # -------------------------------
    # Process each filter (AND conditions)
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        normalized_field = field.lower().strip()
        condition_upper = condition.upper()

        # -------------------------------
        # CHILD TABLE FILTER
        # -------------------------------
        if normalized_field in child_field_map:
            child_table, child_col = child_field_map[normalized_field]

            # Normalize date if it's a date field
            if normalized_field in ["activities_date", "date_of_payment"]:
                value = normalize_date(str(value))
                

            # IN / NOT IN
            if condition_upper in ["IN", "NOT IN"]:
                if isinstance(value, list):
                    placeholders = ", ".join(["%s"] * len(value))
                    where_clauses.append(f"""
                        EXISTS (
                            SELECT 1 FROM `{child_table}`
                            WHERE parent = `tabPetitioners List`.name
                            AND `{child_col}` {condition_upper} ({placeholders})
                        )
                    """)
                    params.extend(value)
                else:
                    where_clauses.append(f"""
                        EXISTS (
                            SELECT 1 FROM `{child_table}`
                            WHERE parent = `tabPetitioners List`.name
                            AND `{child_col}` {condition_upper} (%s)
                        )
                    """)
                    params.append(value)
            else:
                # normal filter
                where_clauses.append(f"""
                    EXISTS (
                        SELECT 1 FROM `{child_table}`
                        WHERE parent = `tabPetitioners List`.name
                        AND {f'`{child_col}`' if normalized_field not in ["activities_date","date_of_payment"] else f'DATE(`{child_col}`)'} {condition} %s
                    )
                """)
                params.append(value)

            continue  # move to next filter

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------
        # Special case: overall_status = "Inactive"
        if field == "overall_status" and str(value).strip().lower() == "%inactive%":
            inactive_statuses = ["SNPD", "DIED", "EXPELLED", "DROPPED"] 
            placeholders = ", ".join(["%s"] * len(inactive_statuses))
            where_clauses.append(f"overall_status IN ({placeholders})")
            params.extend(inactive_statuses)
            continue

        # Normalize date fields
        if field.lower() in ["date_raised", "date_passed", "date_initiated"]:
            value = normalize_date(str(value))
            where_clauses.append(f"DATE(`{field}`) {condition} %s")
            params.append(value)
            continue

        # IN / NOT IN
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(f"`{field}` {condition_upper} ({placeholders})")
                params.extend(value)
            else:
                where_clauses.append(f"`{field}` {condition_upper} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(full_name) LIKE %s",
            "LOWER(position) LIKE %s",
            "LOWER(overall_status) LIKE %s",
            "CAST(TIMESTAMPDIFF(YEAR, date_raised, CURDATE()) AS CHAR) LIKE %s"
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * 4)

    # -------------------------------
    # OR status filter
    # -------------------------------
    # where_clauses.append(
    #     "(LOWER(overall_status) LIKE '%%active%%' OR LOWER(overall_status) LIKE '%%demitted%%')"
    # )

    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabPetitioners List`
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(
        f"""
        SELECT
            name, member_key, full_name, date_raised,
            overall_status, district, lodge
        FROM `tabPetitioners List`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )

  # Fetch masonic_service_records child rows in one query
    if data:
        names = [r["name"] for r in data]
        placeholders = ", ".join(["%s"] * len(names))
        records = frappe.db.sql(
            f"""
            SELECT parent, record_type, record_value, lodge_no, lodge_name, date_encoded, additional_info, date_official, record, record_encoder
            FROM `tabMasonic Service Records`
            WHERE parent IN ({placeholders})
            ORDER BY creation ASC
            """,
            names,
            as_dict=True
        )

        # Group by parent
        records_map = {}
        for record in records:
            records_map.setdefault(record["parent"], []).append(record)

        for row in data:
            row["masonic_service_records"] = records_map.get(row["name"], [])


    return {"data": data}

@frappe.whitelist()
def search_district(filters: str = "[]",search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "district asc"):
  # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []
    
    for f in filters_list:
            if not isinstance(f, list) or len(f) != 3:
                continue

            field, condition, value = f
            normalized_field = field.lower().strip()
            condition_upper = condition.upper()

            # -------------------------------
            # Normalize date fields
            # -------------------------------
            if normalized_field in ["institution_date", "constitution_date", "creation", "modified"]:
                value = normalize_date(str(value))
                where_clauses.append(f"DATE(`{field}`) {condition} %s")
                params.append(value)
                continue

            # -------------------------------
            # IN / NOT IN
            # -------------------------------
            if condition_upper in ["IN", "NOT IN"]:
                if isinstance(value, list):
                    placeholders = ", ".join(["%s"] * len(value))
                    where_clauses.append(
                        f"`{field}` {condition_upper} ({placeholders})"
                    )
                    params.extend(value)
                else:
                    where_clauses.append(
                        f"`{field}` {condition_upper} (%s)"
                    )
                    params.append(value)

            # -------------------------------
            # Normal filter
            # -------------------------------
            else:
                where_clauses.append(f"`{field}` {condition} %s")
                params.append(value)
    
    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(district) LIKE %s",
            "LOWER(district_code) LIKE %s",
            "LOWER(institution_date) LIKE %s",
            "LOWER(status) LIKE %s",
            "LOWER(location) LIKE %s"
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * 5)

    # Final WHERE clause
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(f"""
            SELECT COUNT(*) AS total
            FROM `tabDistrict`
            WHERE {where_sql}
        """, params, as_dict=True)
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(f"""
        SELECT
            district, district_code, institution_date, status, location, name
        FROM `tabDistrict`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
    """, params + [limit, limit_start], as_dict=True)

    return {"data": data}


@frappe.whitelist()
def search_lodge(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "lodge_name asc"):
    
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    try:
        where_clauses = []
        params = []
        # -------------------------------
        # Process each filter (AND conditions)
        # -------------------------------
        for f in filters_list:
            if not isinstance(f, list) or len(f) != 3:
                continue

            field, condition, value = f
            normalized_field = field.lower().strip()
            condition_upper = condition.upper()

            # -------------------------------
            # Normalize date fields
            # -------------------------------
            if normalized_field in ["institution_date", "constitution_date", "creation", "modified"]:
                value = normalize_date(str(value))
                where_clauses.append(f"DATE(`{field}`) {condition} %s")
                params.append(value)
                continue

            # -------------------------------
            # IN / NOT IN
            # -------------------------------
            if condition_upper in ["IN", "NOT IN"]:
                if isinstance(value, list):
                    placeholders = ", ".join(["%s"] * len(value))
                    where_clauses.append(
                        f"`{field}` {condition_upper} ({placeholders})"
                    )
                    params.extend(value)
                else:
                    where_clauses.append(
                        f"`{field}` {condition_upper} (%s)"
                    )
                    params.append(value)

            # -------------------------------
            # Normal filter
            # -------------------------------
            else:
                where_clauses.append(f"`{field}` {condition} %s")
                params.append(value)
        # -------------------------------
        # OR SEARCH
        # -------------------------------
        if search:
            search_lower = str(search).lower()
            search_param = f"%{search_lower}%"
            or_parts = [
                "LOWER(lodge_no) LIKE %s",
                "LOWER(lodge_name) LIKE %s",
                "LOWER(lodge_district) LIKE %s",
                "LOWER(status) LIKE %s",
                "LOWER(location) LIKE %s",
                "LOWER(institution_date) LIKE %s",
                "LOWER(constitution_date) LIKE %s"
            ]
            where_clauses.append("(" + " OR ".join(or_parts) + ")")
            params.extend([search_param] * len(or_parts))

        # Final WHERE clause
        where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

        # -------------------------------
        # Normalize ORDER BY
        # -------------------------------
        parts = order_by.split()

        field = parts[0] if parts else "lodge_name"
        direction = parts[1].upper() if len(parts) > 1 else "ASC"

        # Numeric sort for lodge_no
        if field == "lodge_no":
            order_by = f"CAST(`lodge_no` AS UNSIGNED) {direction}"
        else:
            order_by = f"`{field}` {direction}"
            
        # -------------------------------
        # COUNT MODE
        # -------------------------------
        if not limit:
            count = frappe.db.sql(f"""
                SELECT COUNT(*) AS total
                FROM `tabLodge List`
                WHERE {where_sql}
            """, params, as_dict=True)
            return {"count": count[0].total}

        # -------------------------------
        # PAGINATION MODE
        # -------------------------------
        data = frappe.db.sql(f"""
            SELECT
                *
            FROM `tabLodge List`
            WHERE {where_sql}
            ORDER BY {order_by}
            LIMIT %s OFFSET %s
        """, params + [limit, limit_start], as_dict=True)

        return {"data": data}
    
    except Exception as e:
        frappe.log_error(f"search_lodge error: {frappe.get_traceback()}")
        raise e

def get_date_completed_range(filter_value: str):
    today = date.today()
    day = today.day
    month = today.month
    year = today.year

    # Identify today's bucket
    if 10 <= day <= 19:
        today_bucket = "A"
    elif 20 <= day <= 29:
        today_bucket = "B"
    else:
        today_bucket = "C"

    # Bucket definitions (day ranges)
    buckets = {
        "A": (10, 19),
        "B": (20, 29),
        "C": ("C", "C"),  # special: 30–31 OR 1–9
    }

    # Determine target bucket
    if filter_value == "for publish":
        target_bucket = today_bucket
    elif filter_value == "published":
        target_bucket = {
            "A": "C",
            "B": "A",
            "C": "B",
        }[today_bucket]
    else:
        return None

    # --- Calculate date ranges ---
    if target_bucket == "C":
        # Bucket C = 30–31 previous month + 1–9 current month
        if month == 1:
            # January → previous month is December of last year
            prev_month = 12
            prev_year = year - 1
        else:
            prev_month = month - 1
            prev_year = year

        # Start date = 30th of previous month
        start_date = date(prev_year, prev_month, 30)
        # End date = 9th of current month
        end_date = date(year, month, 9)
    else:
        # Bucket A or B = only current month
        if target_bucket == "A":
            start_day, end_day = 10, 19
        else:  # B
            start_day, end_day = 20, 29
        start_date = date(year, month, start_day)
        end_date = date(year, month, end_day)

    # Return SQL condition
    return f"(date_completed BETWEEN '{start_date}' AND '{end_date}')"


# OLD NEED CLARIFICATION
# def get_date_completed_circular():
#     today = date.today()
#     day = today.day
#     month = today.month
#     year = today.year

#     # Determine today's bucket
#     if 10 <= day <= 19:
#         today_bucket = "A"
#     elif 20 <= day <= 29:
#         today_bucket = "B"
#     else:  # 30/31/1–9
#         today_bucket = "C"

#     prev_bucket = {"A": "C", "B": "A", "C": "B"}[today_bucket]

#     # Previous month logic
#     if month == 1:
#         prev_month = 12
#         prev_year = year - 1
#     else:
#         prev_month = month - 1
#         prev_year = year

#     # -------- Calculate Date Range --------

#     if prev_bucket == "A":
#         # 10–19
#         # Same month if today is B
#         if today_bucket == "B":
#             start_date = date(year, month, 10)
#             end_date = date(year, month, 19)
#         else:
#             start_date = date(prev_year, prev_month, 10)
#             end_date = date(prev_year, prev_month, 19)

#     elif prev_bucket == "B":
#         # 20–29
#         if today_bucket == "C":
#             # Must use previous month
#             last_day = min(29, calendar.monthrange(prev_year, prev_month)[1])
#             start_date = date(prev_year, prev_month, 20)
#             end_date = date(prev_year, prev_month, last_day)
#         else:
#             last_day = min(29, calendar.monthrange(year, month)[1])
#             start_date = date(year, month, 20)
#             end_date = date(year, month, last_day)

#     else:  # prev_bucket == "C"
#         # 30/31 previous month + 1–9 current month
#         last_day_prev = calendar.monthrange(prev_year, prev_month)[1]
#         start_day = 30 if last_day_prev >= 30 else last_day_prev
#         start_date = date(prev_year, prev_month, start_day)
#         end_date = date(year, month, 9)

#     return f"(date_completed BETWEEN '{start_date}' AND '{end_date}')"

# NEW NEED CLARIFICATION
def get_date_completed_circular():
    today = date.today()

    year = today.year
    month = today.month
    day = today.day

    if 1 <= day <= 10:
        start_date = date(year, month, 1)
        end_date = date(year, month, 10)

    elif 11 <= day <= 20:
        start_date = date(year, month, 11)
        end_date = date(year, month, 20)

    else:  # 21 → end of month
        last_day = calendar.monthrange(year, month)[1]
        start_date = date(year, month, 21)
        end_date = date(year, month, last_day)

    return f"(date_completed BETWEEN '{start_date}' AND '{end_date}')"
# def get_date_completed_circular_members():
#     today = date.today()
#     month = today.month
#     year = today.year
    
#     start_date = date(year, month, 1)
#     last_day = min(29, calendar.monthrange(year, month)[1])
#     end_date = date(year, month, last_day)

#     # Return SQL condition
#     return f"(date BETWEEN '{start_date}' AND '{end_date}')"

# def get_date_completed_circular_members():
#     today = date.today()
#     month = today.month
#     year = today.year

#     start_date = date(year, month, 1)
#     end_date = date(year, month, calendar.monthrange(year, month)[1])

#     return f"""
#         EXISTS (
#             SELECT 1
#             FROM `tabHistory Logs` h
#             WHERE h.parent = `tabMonthly Member Report`.name
#             AND h.action = 'For Publish'
#             AND DATE(h.date_completed)
#                 BETWEEN '{start_date}' AND '{end_date}'
#         )
#     """

def get_date_completed_circular_members():
    today = date.today()

    return f"""
        EXISTS (
            SELECT 1
            FROM `tabHistory Logs` h
            WHERE h.parent = `tabMonthly Member Report`.name
            AND h.action = 'For Publish'
            AND DATE(h.date_completed) <= '{today}'
        )
    """

def get_date_applied_case_circular():
    today = date.today()
    year = today.year
    month = today.month
    day = today.day

    if 1 <= day <= 10:
        start_date = date(year, month, 1)
        end_date = date(year, month, 10)

    elif 11 <= day <= 20:
        start_date = date(year, month, 11)
        end_date = date(year, month, 20)

    else:
        last_day = calendar.monthrange(year, month)[1]
        start_date = date(year, month, 21)
        end_date = date(year, month, last_day)

    return f"(date_applied BETWEEN '{start_date}' AND '{end_date}')"

@frappe.whitelist()
def search_petition(
    filters: str = "[]",
    search: str = "",
    limit: int = None,
    limit_start: int = 0,
    order_by: str = "last_name asc"
):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Allowed parent fields
    # -------------------------------
    parent_field_map = {
        "name": "p.name",
        "status": "p.status",
        "type": "p.type",
        "petitioner": "p.petitioner",
        "petitioner_name": "p.petitioner_name",
        "member": "p.member",
        "member_name": "p.member_name",
        "new_lodge": "p.new_lodge",
        "new_lodge_no": "p.new_lodge_no",
        "new_lodge_name": "p.new_lodge_name",
        "creation": "p.creation",
        "presented": "p.presented",
        "elected": "p.elected",
        "date_of_birth": "p.date_of_birth",
        "date_published": "p.date_published",
        "residence_address": "p.residence_address",
        "occupation": "p.occupation",
    }

    # -------------------------------
    # Child Table Field Mapping
    # -------------------------------
    child_field_map = {
        "date_of_birth": ("tabPetitioners List", "date_of_birth"),
    }

    # -------------------------------
    # Allowed filter operators
    # -------------------------------
    allowed_operators = {
        "=", "!=", "<>", ">", "<", ">=", "<=",
        "LIKE", "NOT LIKE", "IN", "NOT IN"
    }

    # -------------------------------
    # Process each filter
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f

        normalized_field = str(field).lower().strip()
        condition_upper = str(condition).upper().strip()

        if condition_upper not in allowed_operators:
            continue

        # -------------------------------
        # DATE_COMPLETED + STATUS LOGIC
        # -------------------------------
        if normalized_field == "date_completed":
            normalized_value = (
                str(value).lower().replace("%", "").strip()
            )

            if normalized_value in ["published", "for publish"]:
                date_condition = get_date_completed_range(
                    normalized_value
                )

                if date_condition:
                    # Ensure get_date_completed_range()
                    # uses p.date_published / other p-prefixed fields.
                    where_clauses.append(date_condition)

            continue

        # -------------------------------
        # CHILD TABLE FILTER
        # -------------------------------
        if normalized_field in child_field_map:
            child_table, child_col = child_field_map[normalized_field]

            if normalized_field == "date_of_birth":
                value = normalize_date(str(value))

            child_column = (
                f"DATE(`{child_col}`)"
                if normalized_field == "date_of_birth"
                else f"`{child_col}`"
            )

            if condition_upper in ["IN", "NOT IN"]:
                if isinstance(value, list):
                    if not value:
                        where_clauses.append(
                            "1=0" if condition_upper == "IN" else "1=1"
                        )
                        continue

                    placeholders = ", ".join(["%s"] * len(value))

                    where_clauses.append(f"""
                        EXISTS (
                            SELECT 1
                            FROM `{child_table}`
                            WHERE `petitioner` = p.name
                            AND {child_column} {condition_upper}
                                ({placeholders})
                        )
                    """)

                    params.extend(value)

                else:
                    where_clauses.append(f"""
                        EXISTS (
                            SELECT 1
                            FROM `{child_table}`
                            WHERE `petitioner` = p.name
                            AND {child_column} {condition_upper} (%s)
                        )
                    """)

                    params.append(value)

            else:
                where_clauses.append(f"""
                    EXISTS (
                        SELECT 1
                        FROM `{child_table}`
                        WHERE `petitioner` = p.name
                        AND {child_column} {condition_upper} %s
                    )
                """)

                params.append(value)

            continue

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------
        column = parent_field_map.get(normalized_field)

        # Ignore fields that are not in the whitelist
        if not column:
            continue

        # Normalize creation date
        if normalized_field == "creation":
            value = normalize_date(str(value))
            column = f"DATE({column})"

        # Empty value: IS NULL OR empty string
        if condition_upper == "=" and value in ["", None]:
            where_clauses.append(
                f"({column} IS NULL OR {column} = '')"
            )
            continue

        # Empty value: IS NOT NULL AND not empty
        if condition_upper in ["!=", "<>"] and value in ["", None]:
            where_clauses.append(
                f"({column} IS NOT NULL AND {column} != '')"
            )
            continue

        # IN / NOT IN
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                if not value:
                    where_clauses.append(
                        "1=0" if condition_upper == "IN" else "1=1"
                    )
                    continue

                placeholders = ", ".join(["%s"] * len(value))

                where_clauses.append(
                    f"{column} {condition_upper} ({placeholders})"
                )

                params.extend(value)

            else:
                where_clauses.append(
                    f"{column} {condition_upper} (%s)"
                )
                params.append(value)

        else:
            where_clauses.append(
                f"{column} {condition_upper} %s"
            )
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_param = f"%{str(search).lower()}%"

        or_parts = [
            "LOWER(p.name) LIKE %s",
            "LOWER(p.petitioner_name) LIKE %s",
            "LOWER(p.member_name) LIKE %s",
            "LOWER(p.status) LIKE %s",
            "LOWER(p.new_lodge) LIKE %s",
            "LOWER(p.type) LIKE %s",
        ]

        where_clauses.append(
            "(" + " OR ".join(or_parts) + ")"
        )

        params.extend([search_param] * len(or_parts))

    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = (
        " AND ".join(where_clauses)
        if where_clauses
        else "1=1"
    )

    # -------------------------------
    # Shared FROM / JOIN
    # -------------------------------
    from_sql = """
        FROM `tabPetitions` p

        LEFT JOIN `tabMembers` m
            ON m.name = p.member

        LEFT JOIN `tabPetitioners List` pt
            ON pt.name = p.petitioner
    """

    # -------------------------------
    # ORDER BY whitelist
    # -------------------------------
    order_map = {
        "name": "p.name",
        "status": "p.status",
        "type": "p.type",
        "creation": "p.creation",
        "presented": "p.presented",
        "elected": "p.elected",
        "date_published": "p.date_published",
        "petitioner_name": "p.petitioner_name",
        "new_lodge": "p.new_lodge",

        # Sort using the linked DocType surnames
        "last_name": """
            LOWER(TRIM(
                COALESCE(
                    NULLIF(m.last_name, ''),
                    NULLIF(pt.last_name, '')
                )
            ))
        """,
    }

    # Parse "field direction"
    order_parts = str(order_by).strip().split()

    sort_field = order_parts[0].lower() if order_parts else "last_name"
    sort_direction = (
        order_parts[1].upper()
        if len(order_parts) > 1
        else "ASC"
    )

    if sort_field not in order_map:
        sort_field = "last_name"

    if sort_direction not in ["ASC", "DESC"]:
        sort_direction = "ASC"

    order_sql = f"""
        {order_map[sort_field]} {sort_direction},
        p.creation DESC,
        p.name DESC
    """

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if limit is None:
        result = frappe.db.sql(
            f"""
            SELECT COUNT(DISTINCT p.name) AS total
            {from_sql}
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )

        return {"count": result[0]["total"] if result else 0}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    limit = int(limit)
    limit_start = int(limit_start)

    data = frappe.db.sql(
        f"""
        SELECT
            p.name,
            p.status,
            p.type,
            p.petitioner_name,
            p.new_lodge,
            p.new_lodge_no,
            p.new_lodge_name,
            p.petitioner,
            p.creation,
            p.presented,
            p.elected,
            p.date_of_birth,
            p.residence_address,
            p.occupation,
            p.member_name,
            p.member,
            p.date_published,

            COALESCE(
                NULLIF(m.last_name, ''),
                NULLIF(pt.last_name, '')
            ) AS last_name
        {from_sql}

        WHERE {where_sql}

        ORDER BY {order_sql}

        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )

    # -------------------------------
    # Fetch history_logs child rows
    # -------------------------------
    if data:
        names = [r["name"] for r in data]
        placeholders = ", ".join(["%s"] * len(names))

        logs = frappe.db.sql(
            f"""
            SELECT
                parent,
                participant,
                action,
                remarks,
                date_completed
            FROM `tabHistory Logs`
            WHERE parent IN ({placeholders})
            ORDER BY creation ASC
            """,
            names,
            as_dict=True
        )

        logs_map = {}

        for log in logs:
            logs_map.setdefault(log["parent"], []).append(log)

        for row in data:
            row["history_logs"] = logs_map.get(row["name"], [])

    return {"data": data}
@frappe.whitelist()
def search_petition_circular():

    where_clauses = []

    where_clauses.append(
        "status IN ('FOR PUBLISH', 'REJECTED')"  # only these 2 statuses are relevant for circular
    )

    where_clauses.append(
        "(circular12_status IS NULL OR circular12_status NOT IN ('DRAFT', 'PUBLISHED'))"
    )  

    # -------------------------------
    # DATE_COMPLETED + STATUS LOGIC
    # -------------------------------

    # date_condition = get_date_completed_circular()
    date_condition = "date_completed <= CURDATE()"
    if date_condition:
        where_clauses.append(date_condition)

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    data = frappe.db.sql(
        f"""
        SELECT
            p.name, p.status, p.petitioner_name, p.new_lodge, p.type, p.presented, p.date_completed, p.new_lodge_no, p.new_lodge_name, p.petitioner,
            pt.occupation AS occupation,
            pt.short_residence_address AS short_residence_address,
            p.member, p.member_name
        FROM `tabPetitions` p
        LEFT JOIN `tabPetitioners List` pt
            ON pt.name = p.petitioner
        WHERE {where_sql}
        """,
        as_dict=True
    )

    return {"data": data,
            "date_condition": date_condition
            }

@frappe.whitelist()
def search_member_circular():

    where_clauses = []  # only these 2 statuses are relevant for circular
    
    # where_clauses.append(
    #     "status IN ('Completed')"  # only these 2 statuses are relevant for circular
    # )

    where_clauses.append(
        "(circular12_status IS NULL OR circular12_status NOT IN ('DRAFT', 'PUBLISHED'))"
    )  

    # where_clauses.append("status != 'Draft'") 
    where_clauses.append("status = 'For Publish'")

    # -------------------------------
    # DATE_COMPLETED + STATUS LOGIC
    # -------------------------------

    date_condition = get_date_completed_circular_members()
    if date_condition:
        where_clauses.append(date_condition)

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    data = frappe.db.sql(
        f"""
        SELECT name
        FROM `tabMonthly Member Report` 
        WHERE {where_sql}
        """,
        as_dict=True
    )

    result = []

    for p in data: 
        doc = frappe.get_doc("Monthly Member Report", p.name)

        result.append({
            "name": doc.name,
            "status": doc.status,
            "lodge_name": doc.lodge_name,
            "lodge_no": doc.lodge_no,
            "date": doc.date,
            "restored": doc.restored,
            "petition_for_degrees_received": doc.petition_for_degrees_received,
            "petition_for_degrees_elected": doc.petition_for_degrees_elected,
            "petition_for_degrees_rejected": doc.petition_for_degrees_rejected,
            "petitions_for_affiliation_received": doc.petitions_for_affiliation_received,
            "petitions_for_affiliation_approved": doc.petitions_for_affiliation_approved,
            "petitions_for_affiliation_rejected": doc.petitions_for_affiliation_rejected,
            "iniated": doc.initiated,
            "passed": doc.passed,
            "raised": doc.raised,
            "snpd": doc.snpd,
            "sna": doc.sna,
            "sfc_suspended_for_a_cause": doc.sfc_suspended_for_a_cause,
            "other_suspension": doc.other_suspension,
            "given_dimit": doc.given_dimit,
            "died": doc.died,
            "expelled": doc.expelled,
            "dropped_from_the_roll": doc.dropped_from_the_roll            
        })

    return {"data": result}


def search_event_members(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "full_name asc"):

    import json

    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # AND FILTERS
    # -------------------------------
    for f in filters_list:
        # ensure filter is valid
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f

        # Normal filter
        if condition.upper() in ["IN", "NOT IN"]:
            # handle IN clauses correctly
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(f"`{field}` {condition} ({placeholders})")
                params.extend(value)
            else:
                # fallback if value is not list
                where_clauses.append(f"`{field}` {condition} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # OR 
    # -------------------------------
    or_parts = [
        "LOWER(overall_status) LIKE %ACTIVE",
        "LOWER(overall_status) LIKE %DEMITTED"
    ]
    where_clauses.append("(" + " OR ".join(or_parts) + ")")
    params.extend(2)

    # Final WHERE clause
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(f"""
            SELECT COUNT(*) AS total
            FROM `tabMembers`
            WHERE {where_sql}
        """, params, as_dict=True)
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(f"""
        SELECT
            name, member_key, full_name, date_raised,
            overall_status, district, lodge
        FROM `tabMembers`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
    """, params + [limit, limit_start], as_dict=True)

    return {"data": data}
    
@frappe.whitelist()
def search_regional(
    filters: str = "[]",
    search: str = "",
    limit: int = None,
    limit_start: int = 0,
    order_by: str = "region asc"
):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Process filters
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        condition_upper = condition.upper()

        # -------------------------------
        # CHILD TABLE FILTER
        # -------------------------------
        if field == "districts":
            if condition_upper in ["IN", "NOT IN"] and isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))

                where_clauses.append(f"""
                    EXISTS (
                        SELECT 1
                        FROM `tabDistricts of Region`
                        WHERE parent = `tabRegional`.name
                        AND district {condition_upper} ({placeholders})
                    )
                """)

                params.extend(value)

            else:
                where_clauses.append(f"""
                    EXISTS (
                        SELECT 1
                        FROM `tabDistricts of Region`
                        WHERE parent = `tabRegional`.name
                        AND district {condition} %s
                    )
                """)

                params.append(value)

            continue

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(
                    f"`{field}` {condition_upper} ({placeholders})"
                )
                params.extend(value)
            else:
                where_clauses.append(f"`{field}` {condition_upper} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # SEARCH
    # -------------------------------
    if search:
        search_param = f"%{search.lower()}%"

        where_clauses.append("""
            (
                LOWER(region) LIKE %s
            )
        """)

        params.append(search_param)

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabRegional`
            WHERE {where_sql}
            """,
            params,
            as_dict=True,
        )

        return {"count": count[0].total}

    # -------------------------------
    # FETCH PARENTS
    # -------------------------------
    regionals = frappe.db.sql(
        f"""
        SELECT
            name,
            region
        FROM `tabRegional`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True,
    )

    # -------------------------------
    # FETCH CHILD TABLE
    # -------------------------------
    if regionals:
        names = [r["name"] for r in regionals]
        placeholders = ", ".join(["%s"] * len(names))

        districts = frappe.db.sql(
            f"""
            SELECT
                parent,
                district
            FROM `tabDistricts of Region`
            WHERE parent IN ({placeholders})
            ORDER BY idx
            """,
            names,
            as_dict=True,
        )

        district_map = {}

        for d in districts:
            district_map.setdefault(d["parent"], []).append(d)

        for row in regionals:
            row["districts"] = district_map.get(row["name"], [])

    return {"data": regionals}

# @frappe.whitelist()
# def search_regional(
#     filters: str = "[]",
#     search: str = "",
#     limit: int = None,
#     limit_start: int = 0,
#     order_by: str = "region asc"
# ):
#     try:
#         filters_list = frappe.parse_json(filters)
#     except Exception:
#         filters_list = []
    
#     try:
#         parent_filters = []

#         # -------------------------------
#         # FILTER (If districts filter exists)
#         # -------------------------------
#         district_filter = None

#         for f in filters_list:
#             if len(f) != 3:
#                 continue

#             field, condition, value = f

#             if field == "district":
#                 district_filter = value
#             else:
#                 parent_filters.append([field, condition, value])
            
#         # -------------------------------
#         # SEARCH (Regional only)
#         # -------------------------------
#         if search:
#             parent_filters.append(["region", "like", f"%{search}%"])

#         # -------------------------------
#         # COUNT MODE
#         # -------------------------------
#         if not limit:
#             total = frappe.db.count("Regional", filters=filters)
#             return {"count": total}

#         # -------------------------------
#         # PAGINATION (Parent only)
#         # -------------------------------
#         regionals = frappe.get_all(
#             "Regional",
#             filters=filters,
#             fields=["name", "region"],
#             order_by=order_by,
#             limit_start=limit_start,
#             limit_page_length=limit,
#         )

#         # -------------------------------
#         # FETCH FULL DOCS (with children)
#         # -------------------------------
#         data = []
#         for r in regionals:
#             doc = frappe.get_doc("Regional", r.name)

#             data.append({
#                 "name": doc.name,
#                 "region": doc.region,
#                 "districts": doc.districts  # CHILD TABLE FIELDNAME
#             })

#         return {"data": data}

#     except Exception:
#         frappe.log_error(frappe.get_traceback(), "search_regional error")
#         frappe.throw("Unable to fetch Regional data")
    
@frappe.whitelist()
def search_change_request(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "name asc"):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Process each filter (AND conditions)
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        condition_upper = condition.upper()

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------
        # Normalize date fields
        if field.lower() in ["created"]:
            value = normalize_date(str(value))
            where_clauses.append(f"DATE(`{field}`) {condition} %s")
            params.append(value)
            continue

        # IN / NOT IN
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(f"`{field}` {condition_upper} ({placeholders})")
                params.extend(value)
            else:
                where_clauses.append(f"`{field}` {condition_upper} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(name) LIKE %s",
            "LOWER(full_name) LIKE %s",
            "LOWER(lodge) LIKE %s",
            "LOWER(reason) LIKE %s",
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * 5)

    # -------------------------------
    # OR status filter
    # -------------------------------
    # where_clauses.append(
    #     "(LOWER(overall_status) LIKE '%%active%%' OR LOWER(overall_status) LIKE '%%demitted%%')"
    # )

    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabChange Request`
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(
        f"""
        SELECT
            name, member, full_name, lodge, reason, status, action_date
        FROM `tabChange Request`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )

# Fetch change_request_fields child rows in one query
    if data:
        names = [r["name"] for r in data]
        placeholders = ", ".join(["%s"] * len(names))
        field_rows = frappe.db.sql(
            f"""
            SELECT parent, category, field_name, new_value, status, name
            FROM `tabChange Request Fields`
            WHERE parent IN ({placeholders})
            ORDER BY creation ASC
            """,
            names,
            as_dict=True
        )

        # Group by parent
        field_rows_map = {}
        for field in field_rows:
            field_rows_map.setdefault(field["parent"], []).append(field)

        for row in data:
            row["change_request_fields"] = field_rows_map.get(row["name"], [])

    return {"data": data}

@frappe.whitelist()
def search_circular12(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "name asc"):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Process each filter (AND conditions)
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        normalized_field = field.lower().strip()
        condition_upper = condition.upper()

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------

        # Normalize date fields
        if field.lower() in ["date_created"]:
            value = normalize_date(str(value))
            where_clauses.append(f"DATE(`{field}`) {condition} %s")
            params.append(value)
            continue

        # IN / NOT IN
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(f"`{field}` {condition_upper} ({placeholders})")
                params.extend(value)
            else:
                where_clauses.append(f"`{field}` {condition_upper} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(name) LIKE %s",
            "LOWER(status) LIKE %s"
            # "CAST(TIMESTAMPDIFF(YEAR, date_raised, CURDATE()) AS CHAR) LIKE %s"
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * 4)

    # -------------------------------
    # OR status filter
    # -------------------------------
    # where_clauses.append(
    #     "(LOWER(overall_status) LIKE '%%active%%' OR LOWER(overall_status) LIKE '%%demitted%%')"
    # )

    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabCircular 12`
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(
        f"""
        SELECT
            name, status, date_created, date_published, member, member_name
        FROM `tabCircular 12`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )

    return {"data": data}

@frappe.whitelist()
def search_officers(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "o.modified DESC", status: str =""):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Process each filter (AND conditions)
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        condition_upper = condition.upper()

        # -------------------------------
        # FIELD → TABLE ALIAS MAPPING
        # -------------------------------
        table_alias = "o"
        column_name = field

        if field == "full_name":
            table_alias = "m"
            column_name = "full_name"

        # -------------------------------
        # Normalize date fields
        # -------------------------------
        if field.lower() in ["created"]:
            value = normalize_date(str(value))
            where_clauses.append(
                f"DATE({table_alias}.`{column_name}`) {condition} %s"
            )
            params.append(value)
            continue

        # -------------------------------
        # IN / NOT IN
        # -------------------------------
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(
                    f"{table_alias}.`{column_name}` {condition_upper} ({placeholders})"
                )
                params.extend(value)
            else:
                where_clauses.append(
                    f"{table_alias}.`{column_name}` {condition_upper} (%s)"
                )
                params.append(value)
        else:
            where_clauses.append(
                f"{table_alias}.`{column_name}` {condition} %s"
            )
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(o.year) LIKE %s",
            "LOWER(o.district) LIKE %s",
            "LOWER(o.lodge_no) LIKE %s",
            "LOWER(o.lodge_name) LIKE %s",
            "LOWER(o.type) LIKE %s",
            "LOWER(o.position) LIKE %s",
            "LOWER(o.`dual`) LIKE %s",
            "LOWER(m.full_name) LIKE %s",
            "LOWER(o.remarks) LIKE %s",
            "LOWER(o.status) LIKE %s",
            
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * len(or_parts))
    # -------------------------------
    # OR status filter
    # -------------------------------
    # -------------------------------
    # STATUS FILTER (AND)
    # -------------------------------
    if status:
        status_lower = status.lower()

        if status_lower == "posted":
            where_clauses.append("o.status = %s")
            params.append("Posted")

        if status_lower == "created":
            where_clauses.append("o.status = %s")
            params.append("created")

        if status_lower == "returned":
            where_clauses.append("o.status = %s")
            params.append("returned")
        
        if status_lower == "resubmitted":
            where_clauses.append("o.status = %s")
            params.append("resubmitted")

        elif status_lower == "unposted":
            where_clauses.append("o.status IN (%s, %s, %s)")
            params.extend(["PENDING", "DRAFT", "Unposted"])

        else:
            where_clauses.append("o.status = %s")
            params.append(status)
    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabOfficers` o
            LEFT JOIN `tabMembers` m
                ON m.name = o.member
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    
    data = frappe.db.sql(
        f"""
        SELECT
            o.name,
            o.year,
            o.district,
            o.lodge_no,
            o.lodge_name,
            o.type,
            o.position,
            o.`dual`,
            o.member,
            m.full_name AS member_full_name,
            m.last_name AS member_last_name,
            m.middle_name AS member_middle_name,
            m.first_name AS member_first_name,
            m.lodge AS member_lodge,
            m.name AS member_name,
            o.remarks,
            o.status
        FROM `tabOfficers` o
        LEFT JOIN `tabMembers` m
            ON m.name = o.member
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )
    
    result = []
    for row in data:
        row["member"] = {
            "name": row.get("member_name"),
            "full_name": row.get("member_full_name"),
            "last_name": row.get("member_last_name"),
            "middle_name": row.get("member_middle_name"),
            "first_name": row.get("member_first_name"),
            "lodge_no": row.get("member_lodge")
        }
        result.append(row)

    return {"data": result}

@frappe.whitelist()
def search_minutes(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "modified asc"):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Process each filter (AND conditions)
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        normalized_field = field.lower().strip()
        condition_upper = condition.upper()

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------

        # Normalize date fields
        if field.lower() in ["modified"]:
            value = normalize_date(str(value))
            where_clauses.append(f"DATE(`{field}`) {condition} %s")
            params.append(value)
            continue

        # IN / NOT IN
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(f"`{field}` {condition_upper} ({placeholders})")
                params.extend(value)
            else:
                where_clauses.append(f"`{field}` {condition_upper} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(name) LIKE %s",
            "LOWER(status) LIKE %s",
            "LOWER(meeting_title) LIKE %s",
            "LOWER(lodge_name) LIKE %s",
            "CAST(meeting_date AS CHAR) LIKE %s"
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * len(or_parts))

    # -------------------------------
    # OR status filter
    # -------------------------------
    # where_clauses.append(
    #     "(LOWER(overall_status) LIKE '%%active%%' OR LOWER(overall_status) LIKE '%%demitted%%')"
    # )

    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabMinutes of the Meeting`
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(
        f"""
        SELECT
            name,
            lodge_number,
            lodge_name,
            meeting_date,
            meeting_title,
            meeting_type,
            district,
            venue,
            status,
            modified,
            creation
        FROM `tabMinutes of the Meeting`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )

    if data:
        names = [r["name"] for r in data]
        placeholders = ", ".join(["%s"] * len(names))

        child_tables = {
            "mom_attendees_table": "tabMOM Attendees",
            "committee_table": "tabCommittee Report",
            "balloting_table": "tabBalloting",
            "reception_of_petitions_table": "tabReception of Petitions",
            "other_business_table": "tabOther Business",
            "resolution_and_actions_information_table": "tabResolution and Actions",
            "birthday_celebrants_table": "tabBirthday Celebrants",
            "brethren_visiting_from_other_lodges_table": "tabBrethren Visiting for Other Lodges",
            "tylers_book": "tabTylers Book",
            "past_masters_present_table": "tabPast Masters Present",
            "past_ddgms_present_table": "tabPast DDGMs and Other Dignitaries Present",
            "district_officers_present_copy": "tabDistrict Officers Present",
            "glp_communications_table": "tabGLP Communications",
            "conferral_of_degrees_table": "tabConferral of Degrees",
            "table_mzjc": "tabClosing of the Lodge",
            "history_logs_table": "tabHistory Logs",
            "miscellaneous_business_table": "tabMiscellaneous Business",
        }

        child_maps = {}

        for fieldname, table in child_tables.items():
            rows = frappe.db.sql(
                f"""
                SELECT *
                FROM `{table}`
                WHERE parent IN ({placeholders})
                ORDER BY idx
                """,
                names,
                as_dict=True
            )

            grouped = {}
            for row in rows:
                grouped.setdefault(row["parent"], []).append(row)

            child_maps[fieldname] = grouped

        for row in data:
            for fieldname in child_tables:
                row[fieldname] = child_maps[fieldname].get(row["name"], [])
   
    return {"data": data}

@frappe.whitelist()
def search_pcr(filters: str = "[]", search: str = "", limit: int = None,
                   limit_start: int = 0, order_by: str = "modified asc"):
    # -------------------------------
    # Load filters
    # -------------------------------
    try:
        filters_list = json.loads(filters)
    except Exception:
        filters_list = []

    where_clauses = []
    params = []

    # -------------------------------
    # Process each filter (AND conditions)
    # -------------------------------
    for f in filters_list:
        if not isinstance(f, list) or len(f) != 3:
            continue

        field, condition, value = f
        normalized_field = field.lower().strip()
        condition_upper = condition.upper()

        # -------------------------------
        # NORMAL PARENT FILTER
        # -------------------------------

        # Normalize date fields
        if field.lower() in ["modified"]:
            value = normalize_date(str(value))
            where_clauses.append(f"DATE(`{field}`) {condition} %s")
            params.append(value)
            continue

        # IN / NOT IN
        if condition_upper in ["IN", "NOT IN"]:
            if isinstance(value, list):
                placeholders = ", ".join(["%s"] * len(value))
                where_clauses.append(f"`{field}` {condition_upper} ({placeholders})")
                params.extend(value)
            else:
                where_clauses.append(f"`{field}` {condition_upper} (%s)")
                params.append(value)
        else:
            where_clauses.append(f"`{field}` {condition} %s")
            params.append(value)

    # -------------------------------
    # OR SEARCH
    # -------------------------------
    if search:
        search_lower = str(search).lower()
        search_param = f"%{search_lower}%"
        or_parts = [
            "LOWER(name) LIKE %s",
            "LOWER(status) LIKE %s",
            "LOWER(lodge_name) LIKE %s",
            "CAST(date AS CHAR) LIKE %s"
        ]
        where_clauses.append("(" + " OR ".join(or_parts) + ")")
        params.extend([search_param] * len(or_parts))

    # -------------------------------
    # OR status filter
    # -------------------------------
    # where_clauses.append(
    #     "(LOWER(overall_status) LIKE '%%active%%' OR LOWER(overall_status) LIKE '%%demitted%%')"
    # )

    # -------------------------------
    # Final WHERE SQL
    # -------------------------------
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # -------------------------------
    # COUNT MODE
    # -------------------------------
    if not limit:
        count = frappe.db.sql(
            f"""
            SELECT COUNT(*) AS total
            FROM `tabPost Conferral Report`
            WHERE {where_sql}
            """,
            params,
            as_dict=True
        )
        return {"count": count[0].total}

    # -------------------------------
    # PAGINATION MODE
    # -------------------------------
    data = frappe.db.sql(
        f"""
        SELECT
            name,
            lodge_no,
            lodge_name,
            date,
            district,
            status,
            modified,
            creation
        FROM `tabPost Conferral Report`
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        params + [limit, limit_start],
        as_dict=True
    )

    if data:
        names = [r["name"] for r in data]
        placeholders = ", ".join(["%s"] * len(names))

        child_tables = {
            "petitioners_table": "tabConferral of Degrees",
            "conferral_team_table": "tabConferral Team",
            "signed_pcr_table": "tabSigned PCR",
            "history_logs_table": "tabHistory Logs",
        }

        child_maps = {}

        for fieldname, table in child_tables.items():
            rows = frappe.db.sql(
                f"""
                SELECT *
                FROM `{table}`
                WHERE parent IN ({placeholders})
                ORDER BY idx
                """,
                names,
                as_dict=True
            )

            grouped = {}
            for row in rows:
                grouped.setdefault(row["parent"], []).append(row)

            child_maps[fieldname] = grouped

        for row in data:
            for fieldname in child_tables:
                row[fieldname] = child_maps[fieldname].get(row["name"], [])
   
    return {"data": data}

@frappe.whitelist()
def search_member_by_name(search):
    normalized_search = re.sub(r"[^A-Za-z\s]", "", search).strip()
    normalized_search = re.sub(r"\s+", " ", normalized_search)

    members = frappe.db.sql(
        """
        SELECT name
        FROM `tabMembers`
        WHERE
            LOWER(REGEXP_REPLACE(full_name, '[^A-Za-z ]', ''))
                = LOWER(%(search)s)
            OR LOWER(
                REGEXP_REPLACE(
                    CONCAT_WS(' ', first_name, middle_name, last_name),
                    '[^A-Za-z ]',
                    ''
                )
            ) = LOWER(%(search)s)
        LIMIT 1
        """,
        {"search": normalized_search},
        as_dict=True,
    )

    if not members:
        return None

    return [frappe.get_doc("Members", members[0].name).as_dict()]

# def search_member_by_name(search):
#     return frappe.db.sql(
#         """
#         SELECT *
#         FROM `tabMembers`
#         WHERE
#             LOWER(full_name) = LOWER(%(search)s)
#             OR LOWER(CONCAT_WS(' ',
#                 first_name,
#                 middle_name,
#                 last_name
#             )) = LOWER(%(search)s)
#         LIMIT 1
#         """,
#         {
#             "search": search.strip()
#         },
#         as_dict=True,
#     )
# LIKE MATCH
# def search_member_by_name(search):
#     return frappe.db.sql(
#         """
#         SELECT
#             *
#         FROM `tabMembers`
#         WHERE
#             full_name LIKE %(search)s
#             OR CONCAT_WS(' ',
#                 first_name,
#                 middle_name,
#                 last_name
#             ) LIKE %(search)s
#         ORDER BY full_name
#         LIMIT 20
#         """,
#         {
#             "search": f"%{search}%"
#         },
#         as_dict=True,
#     )


@frappe.whitelist()
def validate_id_number(id_number):
    if not id_number:
        return False

    member_exists = frappe.db.exists(
        "Members",
        {"id_number": id_number}
    )

    petitioner_exists = frappe.db.exists(
        "Petitioners",
        {"id_number": id_number}
    )

    return bool(member_exists or petitioner_exists)