"""Default and user-defined classification categories."""
import sqlite3

from src.constants import FALLBACK_CATEGORY
from src.database import Database
from src.exceptions import DuplicateError, NotFoundError, ProtectedCategoryError
from src.models import Category, utc_now_iso


def _row_to_category(row) -> Category:
    return Category(
        id=row["id"], name=row["name"], description=row["description"],
        is_default=bool(row["is_default"]), is_active=bool(row["is_active"]),
        created_at=row["created_at"],
    )


class CategoryRepository:
    def __init__(self, db: Database):
        self.db = db

    def list_categories(self, active_only: bool = True) -> list[Category]:
        sql = "SELECT * FROM categories"
        if active_only:
            sql += " WHERE is_active = 1"
        sql += " ORDER BY is_default DESC, id"
        with self.db.connect() as conn:
            return [_row_to_category(r) for r in conn.execute(sql).fetchall()]

    def names(self, active_only: bool = True) -> list[str]:
        return [c.name for c in self.list_categories(active_only)]

    def get(self, category_id: int) -> Category:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Category {category_id} not found")
        return _row_to_category(row)

    def get_by_name(self, name: str) -> Category | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM categories WHERE name = ?", (name.strip(),)).fetchone()
        return _row_to_category(row) if row else None

    def add(self, name: str, description: str = "") -> Category:
        """Create a custom category. Names are unique, ignoring upper/lower case."""
        cat = Category(name=name, description=description)  # validates
        try:
            with self.db.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO categories (name, description, is_default, is_active, created_at) "
                    "VALUES (?, ?, 0, 1, ?)",
                    (cat.name, cat.description, utc_now_iso()),
                )
                new_id = cur.lastrowid
        except sqlite3.IntegrityError:
            raise DuplicateError(f"A category named '{cat.name}' already exists") from None
        return self.get(new_id)

    def update(self, category_id: int, name: str | None = None, description: str | None = None) -> Category:
        """Rename and/or change the description. A rename also updates stored analyses and labels."""
        current = self.get(category_id)
        if name is not None and name.strip() != current.name and current.name == FALLBACK_CATEGORY:
            raise ProtectedCategoryError(f"'{FALLBACK_CATEGORY}' is the fallback category and cannot be renamed")
        updated = Category(
            name=current.name if name is None else name,
            description=current.description if description is None else description,
        )
        try:
            with self.db.connect() as conn:
                conn.execute("UPDATE categories SET name = ?, description = ? WHERE id = ?",
                             (updated.name, updated.description, category_id))
                if updated.name != current.name:
                    for table in ("analyses", "manual_labels"):
                        conn.execute(f"UPDATE {table} SET category = ? WHERE category = ?",  # fixed table names
                                     (updated.name, current.name))
        except sqlite3.IntegrityError:
            raise DuplicateError(f"A category named '{updated.name}' already exists") from None
        return self.get(category_id)

    def set_active(self, category_id: int, active: bool) -> Category:
        """Hide/show a category. Nothing is deleted, so history stays intact."""
        current = self.get(category_id)
        if not active and current.name == FALLBACK_CATEGORY:
            raise ProtectedCategoryError(f"'{FALLBACK_CATEGORY}' is the fallback category and cannot be deactivated")
        with self.db.connect() as conn:
            conn.execute("UPDATE categories SET is_active = ? WHERE id = ?", (int(active), category_id))
        return self.get(category_id)
