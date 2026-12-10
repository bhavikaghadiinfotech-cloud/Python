from auth import pwd_context
from database import SessionLocal
from models import AdminUser, Category


def seed_login_users():
    db = SessionLocal()
    try:
        seeds = [
            ("Main Administrator", "admin@novastore.com", "Admin@123", "admin"),
            ("Store User", "user@novastore.com", "User@123", "user"),
        ]
        for name, email, password, role in seeds:
            existing_user = db.query(AdminUser).filter(AdminUser.email == email).first()
            if not existing_user:
                db.add(AdminUser(name=name, email=email, password_hash=pwd_context.hash(password), role=role, is_active=True))
        for name, slug in [("Electronics", "electronics"), ("Home", "home"), ("Fashion", "fashion"), ("Accessories", "accessories")]:
            if not db.query(Category).filter(Category.slug == slug).first():
                db.add(Category(name=name, slug=slug, description=f"{name} products"))
        db.commit()
    finally:
        db.close()
