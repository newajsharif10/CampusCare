"""Seed representative RUET campus demonstration environment.

Idempotent management command for CampusCare v0.11.0.
"""

from contextlib import ExitStack
from datetime import timedelta
import os
from pathlib import Path
import secrets
import stat
import subprocess
from uuid import NAMESPACE_URL, uuid5

from config.database_routing import use_database

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, ResponsibilityScope, User
from facilities.models import Asset, AssetCategory, Facility, FacilityScopeBinding
from maintenance.models import (
    MaintenanceCategory,
    MaintenanceRequest,
    WorkOrder,
    WorkOrderEvent,
    WorkOrderMaintenanceNote,
    WorkOrderVerification,
)


# Minimal 1x1 valid PNG image payload for resolution evidence attachments
SAMPLE_PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de000000"
    "0c49444154789c6360587d160002270179a47e94680000000049454e44ae426082"
)


class Command(BaseCommand):
    help = (
        "Seed representative RUET campus facilities, assets, accounts, and "
        "demonstration maintenance workflows."
    )

    def add_arguments(self, parser):
        parser.add_argument("--database", help="Explicit isolated demo alias (demo).")
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Explicitly authorize seeding RUET demonstration data.",
        )
        parser.add_argument(
            "--output-credentials",
            type=str,
            default="",
            help="Optional path to output generated credentials.",
        )

    def handle(self, *args, **options):
        # 1. Safety Checks: Refuse unconfirmed and production execution
        if not options.get("confirm"):
            raise CommandError(
                "Execution refused: 'seed_ruet_demo' requires the '--confirm' flag "
                "to prevent accidental execution. Usage: python manage.py seed_ruet_demo --confirm"
            )

        is_production = (
            os.environ.get("CAMPUSCARE_ENV", "").lower() == "production"
            or os.environ.get("DJANGO_ENV", "").lower() == "production"
            or os.environ.get("PRODUCTION", "").lower() in {"1", "true", "yes"}
            or getattr(settings, "IS_PRODUCTION", False)
        )
        if is_production:
            raise CommandError(
                "Execution refused: 'seed_ruet_demo' cannot be run in a production environment."
            )

        alias = options.get("database")
        if alias != "demo" or alias not in connections:
            raise CommandError("Configure and explicitly select --database demo.")
        target = connections[alias].settings_dict
        name = settings.CAMPUSCARE_DEMO_DB_NAME
        if not name or target["NAME"] != name or name == connections["default"].settings_dict["NAME"]:
            raise CommandError("The demo database must match the configured name and differ from default.")
        if target["ENGINE"] != "django.db.backends.postgresql":
            raise CommandError("Demo seeding requires an isolated PostgreSQL database.")
        with connections[alias].cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != name:
                raise CommandError("Connected database does not match the demo database name.")

        path = self._credentials_path(options.get("output_credentials"))
        with ExitStack() as files, use_database(alias), transaction.atomic(using=alias):
            # Serialize command runs, including preflight and initial account creation.
            with connections[alias].cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(32000110)")
            missing = User.objects.filter(username__in=self.usernames).count() < len(self.usernames)
            if missing:
                try:
                    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except OSError as error:
                    raise CommandError("New credentials require a fresh writable ignored filename.") from error
                output = files.enter_context(os.fdopen(fd, "w", encoding="utf-8"))

            categories = self._seed_categories()
            facilities = self._seed_facilities()
            assets = self._seed_assets(facilities, categories["asset_categories"])
            accounts, credentials = self._seed_accounts_and_scopes(facilities)
            self._seed_scenarios(facilities, assets, categories["maintenance_categories"], accounts)
            if credentials:
                self._write_credentials_file(output, credentials)
        self.stdout.write("Demo ready. " + ("Credentials recorded." if credentials else "Accounts already exist."))

    usernames = ("ruet_admin", "ruet_coordinator", "ruet_technician", "ruet_student")

    @staticmethod
    def _credentials_path(value):
        root = Path(settings.REPOSITORY_ROOT).resolve()
        path = Path(value or "demo_accounts.v0.11.0.local.txt")
        if not path.is_absolute():
            path = root / path
        # A direct child eliminates symlinked intermediate directories.
        if (path.parent != root or not path.name.endswith(".local.txt") or ":" in path.name
                or path.is_reserved()):
            raise CommandError("Choose a project-root *.local.txt credentials filename.")
        if path.is_symlink() or (path.exists() and (
            not path.is_file() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        )):
            raise CommandError("Unsafe credential destination.")
        try:
            git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            ignored = subprocess.run(["git", "check-ignore", "-q", "--", path.name], cwd=root, env=git_env)
        except OSError as error:
            raise CommandError("Cannot verify Git ignore protection.") from error
        if ignored.returncode:
            raise CommandError("Credential destination must be ignored by Git.")
        return path

    @staticmethod
    def _registry_record(model, *, defaults, **key):
        record, created = model.objects.get_or_create(**key, defaults=defaults)
        if not created:
            for field in ("name", "facility_type", "parent", "facility", "category", "scope_type"):
                if field in defaults and getattr(record, field) != defaults[field]:
                    raise CommandError(f"Conflicting {model.__name__} record for {key}.")
        return record, created

    def _seed_categories(self):
        """Idempotently seed normalized asset and maintenance categories."""
        m_categories = {}
        for code, name in [
            ("HVAC", "Heating, Ventilation & Air Conditioning"),
            ("ELECTRICAL", "Electrical Power & Distribution"),
            ("NETWORKING", "Campus Network & Computing Infrastructure"),
            ("PLUMBING", "Water Supply & Plumbing"),
            ("BUILDING", "Building repairs"), ("FURNITURE", "Furniture"),
            ("CLEANING", "Cleaning and sanitation"), ("OTHER", "Other issue"),
            ("AUDIO_VISUAL", "Laboratory Audio-Visual & Multimedia"),
        ]:
            cat, _ = self._registry_record(MaintenanceCategory,
                code=code, defaults={"name": name, "is_active": True}
            )
            m_categories[code] = cat

        a_categories = {}
        for code, name in [
            ("AC", "Air Conditioners"),
            ("GEN", "Generators & Substation Equipment"),
            ("NET", "Network Switches & Routers"),
            ("PUMP", "Water Pumps & Tanks"),
            ("FAN", "Fans"), ("COMPUTER", "Computers"), ("MONITOR", "Monitors"),
            ("FILTER", "Water Filters"), ("LIGHT", "Lighting"),
            ("PROJ", "Projectors & Classroom Displays"),
        ]:
            cat, _ = self._registry_record(AssetCategory,
                code=code, defaults={"name": name, "is_active": True}
            )
            a_categories[code] = cat

        descriptions = {
            "BUILDING": "Damage to doors, windows, walls or floors.",
            "FURNITURE": "Broken seating, desks or other furniture.",
            "CLEANING": "Cleaning and sanitation in shared spaces.",
            "OTHER": "A campus maintenance issue outside the listed categories.",
            "HVAC": "Cooling, ventilation and air-conditioning faults.",
            "ELECTRICAL": "Power, lighting, sockets and electrical supply faults.",
            "NETWORKING": "Connectivity and campus networking faults.",
            "PLUMBING": "Leaks, drains, pumps and water supply problems.",
            "AUDIO_VISUAL": "Projection, display and classroom audio faults.",
            "FAN": "Air circulation equipment.", "COMPUTER": "Teaching and office computers.",
            "MONITOR": "Computer displays.", "FILTER": "Drinking water filtration equipment.",
            "LIGHT": "Installed lighting fixtures.",
            "AC": "Cooling and air-conditioning units.",
            "GEN": "Backup power and electrical distribution equipment.",
            "NET": "Equipment that routes or switches network traffic.",
            "PUMP": "Equipment that stores or moves water.",
            "PROJ": "Equipment used to display teaching or presentation material.",
        }
        for category in (*m_categories.values(), *a_categories.values()):
            if not category.description:
                category.description = descriptions[category.code]
                category.save(update_fields=["description"])

        return {"maintenance_categories": m_categories, "asset_categories": a_categories}

    def _seed_facilities(self):
        """Use stable codes so upgrades retain every referencing asset and job."""
        kind = Facility.FacilityType
        # Source and verification details are in docs/academic/RUET_Registry.md.
        rows = [
            ("RUET-CSE", "Academic Building-1 (CSE Building)", kind.ACADEMIC_BUILDING, None),
            ("RUET-ECE", "Electrical & Computer Engineering Department", kind.OFFICE, "RUET-CSE"),
            ("RUET-HALL-SI", "Shahid Shahidul Islam Hall", kind.RESIDENTIAL_HALL, None),
            ("RUET-HALL-AH", "Shahid Abdul Hamid Hall", kind.RESIDENTIAL_HALL, None),
            ("RUET-HALL-SEL", "Shahid Lt. Selim Hall", kind.RESIDENTIAL_HALL, None),
            ("RUET-HALL-ZIA", "Shahid President Ziaur Rahman Hall", kind.RESIDENTIAL_HALL, None),
            ("RUET-HALL-FAZ", "Sher-e-Bangla A K Fazlul Huq Hall", kind.RESIDENTIAL_HALL, None),
            ("RUET-HALL-TIN", "Tin Shed Hall (Extension)", kind.RESIDENTIAL_HALL, None),
            ("RUET-AUD", "Central Auditorium", kind.COMMON_AREA, None),
            ("RUET-CAFE", "Cafeteria", kind.COMMON_AREA, None),
            ("RUET-MOSQUE", "Central Mosque", kind.COMMON_AREA, None),
            ("RUET-LIB", "Central Library", kind.ACADEMIC_BUILDING, None),
            ("RUET-ADMIN", "Administration Building", kind.ADMINISTRATIVE_BUILDING, None),
            ("RUET-MED", "Medical Centre", kind.OTHER, None),
            ("RUET-SUBSTATION", "Electrical substation (demo location)", kind.SERVICE_AREA, None),
        ]
        labs = [
            ("SE", "Software Lab (SW Lab)"),
            ("NET", "Network Lab (NW Lab)"),
            ("HPCL", "High-Performance Computing Lab (HPCL)"),
            ("PG", "Postgraduate Lab (PG Lab)"),
            ("OS", "Operating System Lab (OS Lab)"),
            ("HW", "Hardware Lab (HW Lab)"),
            ("ACL", "Algorithm and Computational Lab (ACL)"),
            ("MOBILE", "Mobile Games and Apps Development Lab"),
        ]
        rows.extend((f"RUET-CSE-LAB-{suffix}", name, kind.LABORATORY, "RUET-CSE") for suffix, name in labs)

        # Match the earlier seed's identity and structure before upgrading it.
        legacy = {
            "RUET-CSE": ("Dr. Q.K. Ahmad Bhaban (CSE Building)", "Main Academic Area, West Campus"),
            "RUET-ECE": ("ECE Building", "Academic Complex, North Campus"),
            "RUET-CSE-LAB-SE": ("Software Engineering Lab", "Room 304, 3rd Floor, Dr. Q.K. Ahmad Bhaban"),
            "RUET-CSE-LAB-NET": ("Network and Systems Lab", "Room 306, 3rd Floor, Dr. Q.K. Ahmad Bhaban"),
            "RUET-HALL-SI": ("Shahid Shohidul Islam Hall", "Residential Complex, East Campus"),
            "RUET-HALL-AH": ("Shahid Abdul Hamid Hall", "Residential Complex, East Campus"),
            "RUET-LIB": ("Central Library", "Central Campus Quadrangle"),
            "RUET-ADMIN": ("Administrative Building", "Administrative Plaza"),
            "RUET-MED": ("RUET Medical Center", "Near Main Gate"),
            "RUET-SUBSTATION": ("Central Electrical Substation", "Utility Sector, South Campus"),
        }
        self.upgrading_demo = MaintenanceRequest.objects.filter(
            reference=uuid5(NAMESPACE_URL, "campuscare:ruet-demo:scenario:1"),
            submission_key=uuid5(NAMESPACE_URL, "campuscare:ruet-demo:submission:1"),
            requester__demo_identity=uuid5(NAMESPACE_URL, "campuscare:ruet-demo:user:ruet_student"),
        ).exists()
        facilities = {}
        for code, name, facility_type, parent_code in rows:
            parent = facilities.get(parent_code)
            notes = "3rd floor" if code == "RUET-ECE" else ""
            if self.upgrading_demo and code in legacy:
                old_name, old_notes = legacy[code]
                old = Facility.objects.select_for_update().filter(
                    code=code, name=old_name, parent=None if code == "RUET-ECE" else parent,
                    facility_type=kind.ACADEMIC_BUILDING if code == "RUET-ECE" else facility_type,
                ).first()
                if old:
                    changes = {"name": name, "parent": parent, "facility_type": facility_type}
                    if old.location_notes == old_notes:
                        changes["location_notes"] = notes
                    changed = [key for key, value in changes.items() if getattr(old, key) != value]
                    if changed:
                        for key in changed:
                            setattr(old, key, changes[key])
                        old.save(update_fields=[*changed, "updated_at"])
            facilities[code], _ = self._registry_record(Facility, code=code, defaults={
                "name": name, "facility_type": facility_type, "parent": parent, "location_notes": notes,
            })
        return facilities

    def _demo_asset(self, *, asset_code, defaults):
        name = defaults["name"]
        label = f"Demo — {name}"
        if self.upgrading_demo:
            Asset.objects.filter(asset_code=asset_code, name=name, category=defaults["category"],
                                 facility=defaults["facility"]).update(name=label)
        return self._registry_record(Asset, asset_code=asset_code, defaults={**defaults, "name": label})

    def _seed_assets(self, facilities, a_categories):
        """Idempotently seed RUET equipment and assets."""
        assets = {}

        ac, _ = self._demo_asset(
            asset_code="RUET-AC-CSE-01",
            defaults={
                "name": "Laboratory Air Conditioner (SE Lab)",
                "category": a_categories["AC"],
                "facility": facilities["RUET-CSE-LAB-SE"],
                "manufacturer": "General",
                "model_number": "AUG-24ABAS",
                "status": Asset.Status.NEEDS_ATTENTION,
                "is_active": True,
            },
        )
        assets["ac"] = ac

        proj, _ = self._demo_asset(
            asset_code="RUET-PROJ-ECE-01",
            defaults={
                "name": "Seminar Room Projector",
                "category": a_categories["PROJ"],
                "facility": facilities["RUET-ECE"],
                "manufacturer": "Epson",
                "model_number": "EB-X49",
                "status": Asset.Status.UNDER_MAINTENANCE,
                "is_active": True,
            },
        )
        assets["projector"] = proj

        sw, _ = self._demo_asset(
            asset_code="RUET-SW-NET-01",
            defaults={
                "name": "Network Core Switch (24-Port Gigabit)",
                "category": a_categories["NET"],
                "facility": facilities["RUET-CSE-LAB-NET"],
                "manufacturer": "Cisco",
                "model_number": "Catalyst 2960X",
                "status": Asset.Status.UNDER_MAINTENANCE,
                "is_active": True,
            },
        )
        assets["switch"] = sw

        pump, _ = self._demo_asset(
            asset_code="RUET-PUMP-SI-01",
            defaults={
                "name": "Hall Water Pump #1",
                "category": a_categories["PUMP"],
                "facility": facilities["RUET-HALL-SI"],
                "manufacturer": "Pedrollo",
                "model_number": "HF 5B",
                "status": Asset.Status.UNDER_MAINTENANCE,
                "is_active": True,
            },
        )
        assets["pump"] = pump

        gen, _ = self._demo_asset(
            asset_code="RUET-GEN-SUB-01",
            defaults={
                "name": "Standby Diesel Generator (500 kVA)",
                "category": a_categories["GEN"],
                "facility": facilities["RUET-SUBSTATION"],
                "manufacturer": "Perkins",
                "model_number": "2506A-E15TAG2",
                "status": Asset.Status.UNDER_MAINTENANCE,
                "is_active": True,
            },
        )
        assets["generator"] = gen

        for key, name, category, location in (
            ("FAN", "Ceiling fan", "FAN", "RUET-HALL-AH"),
            ("PC", "Laboratory computer", "COMPUTER", "RUET-CSE-LAB-HW"),
            ("DISPLAY", "Lab monitor", "MONITOR", "RUET-CSE-LAB-HW"),
            ("FILTER", "Drinking water filter", "FILTER", "RUET-CAFE"),
            ("LIGHT", "Entrance light", "LIGHT", "RUET-AUD"),
        ):
            assets[key], _ = self._demo_asset(asset_code=f"RUET-{key}-01", defaults={
                "name": name, "category": a_categories[category], "facility": facilities[location],
                "status": Asset.Status.OPERATIONAL, "is_active": True,
            })

        return assets

    def _seed_accounts_and_scopes(self, facilities):
        """Idempotently seed synthetic demo accounts and authorization scopes."""
        accounts = {}
        new_credentials = {}

        account_definitions = [
            ("ruet_admin", User.SoftwareRole.ADMINISTRATOR, "RUET Admin"),
            ("ruet_coordinator", User.SoftwareRole.FACILITY_COORDINATOR, "RUET Coordinator"),
            ("ruet_technician", User.SoftwareRole.MAINTENANCE_TECHNICIAN, "RUET Technician"),
            ("ruet_student", User.SoftwareRole.REQUESTER, "RUET Student Requester"),
        ]

        for username, role, name in account_definitions:
            user = User.objects.filter(username=username).first()
            identity = uuid5(NAMESPACE_URL, f"campuscare:ruet-demo:user:{username}")
            if user and (user.demo_identity != identity or user.software_role != role
                         or user.is_superuser or user.is_staff or not user.is_active):
                raise CommandError(f"Unrelated or incompatible demo account: {username}")
            if not user:
                generated_password = secrets.token_urlsafe(24)
                user = User.objects.create_user(
                    username=username, password=generated_password, software_role=role,
                    demo_identity=identity, first_name=name.split()[0], last_name=name.split()[-1],
                )
                new_credentials[username] = {
                    "username": username,
                    "role": user.get_software_role_display(),
                    "password": generated_password,
                }
            accounts[username] = user

        # Set up Responsibility Scopes & Bindings for Coordinator and Technician
        scope, created = self._registry_record(ResponsibilityScope,
            name="RUET Campus Facilities Scope",
            defaults={
                "scope_type": ResponsibilityScope.ScopeType.FACILITY,
                "is_active": True,
            },
        )

        if not created:
            members = ResponsibilityAssignment.objects.filter(scope=scope)
            if (not members.exists() or members.exclude(user__in=(accounts["ruet_coordinator"],
                                                                  accounts["ruet_technician"])).exists()):
                raise CommandError("Existing responsibility scope is not an isolated RUET demo scope.")

        for facility in facilities.values():
            FacilityScopeBinding.objects.get_or_create(
                responsibility_scope=scope,
                facility=facility,
                defaults={"is_active": True},
            )

        admin_user = accounts["ruet_admin"]
        # Coordinator Assignment
        ResponsibilityAssignment.objects.get_or_create(
            user=accounts["ruet_coordinator"],
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=scope,
            defaults={
                "is_active": True,
                "starts_at": timezone.now() - timedelta(days=30),
                "created_by": admin_user,
            },
        )
        # Technician Assignment
        ResponsibilityAssignment.objects.get_or_create(
            user=accounts["ruet_technician"],
            capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
            scope=scope,
            defaults={
                "is_active": True,
                "starts_at": timezone.now() - timedelta(days=30),
                "created_by": admin_user,
            },
        )

        return accounts, new_credentials

    def _scenario(self, key, defaults):
        reference = uuid5(NAMESPACE_URL, f"campuscare:ruet-demo:scenario:{key}")
        marker = uuid5(NAMESPACE_URL, f"campuscare:ruet-demo:submission:{key}")
        request, created = MaintenanceRequest.objects.get_or_create(
            reference=reference, defaults={**defaults, "submission_key": marker}
        )
        # Preserve descriptions and titles already submitted under the original seed.
        legacy_titles = {
            "1": "AC cooling failure in Software Engineering Lab",
            "2": "Seminar projector bulb burned out in ECE Building",
            "3": "Core switch port flap in Network and Systems Lab",
            "4": "Water pump abnormal vibration in Shahid Shohidul Islam Hall",
            "5": "Generator startup battery failure in Central Substation",
        }
        if request.submission_key != marker or request.title not in (defaults["title"], legacy_titles.get(key)):
            raise CommandError(f"Demo scenario {key} has an unexpected identity.")
        for field in ("requester", "facility", "asset", "category"):
            if getattr(request, field + "_id") != getattr(defaults[field], "pk", None):
                raise CommandError(f"Unrelated record occupies demo scenario {key}.")
        return request, created

    def _seed_scenarios(self, facilities, assets, m_categories, accounts):
        """Seed independent examples without replaying existing repairs."""
        now = timezone.now()
        student = accounts["ruet_student"]
        coordinator = accounts["ruet_coordinator"]
        technician = accounts["ruet_technician"]
        scenarios = {}

        # -------------------------------------------------------------
        # Scenario 1: Newly submitted laboratory maintenance request
        # -------------------------------------------------------------
        req1, _ = self._scenario(
            "1", defaults={
                "title": "Air conditioner stops cooling during a lab session",
                "requester": student,
                "facility": facilities["RUET-CSE-LAB-SE"],
                "asset": assets["ac"],
                "category": m_categories["HVAC"],
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.HIGH,
                "description": "The laboratory remains warm while the air conditioner is running.",
                "status": MaintenanceRequest.Status.SUBMITTED,
                "submitted_at": now - timedelta(hours=3),
            },
        )
        scenarios["submitted"] = req1

        # -------------------------------------------------------------
        # Scenario 2: Approved and assigned repair
        # -------------------------------------------------------------
        req2, created = self._scenario(
            "2", defaults={
                "title": "Projector lamp fails during a seminar",
                "requester": student,
                "facility": facilities["RUET-ECE"],
                "asset": assets["projector"],
                "category": m_categories["AUDIO_VISUAL"],
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.NORMAL,
                "description": "Main seminar room display projector does not illuminate.",
                "status": MaintenanceRequest.Status.SUBMITTED,
                "submitted_at": now - timedelta(days=1, hours=2),
            },
        )
        if created:
            req2.approve(coordinator)
            wo2 = WorkOrder(
                maintenance_request=req2,
                priority=WorkOrder.Priority.HIGH,
                due_at=now + timedelta(days=2),
                status=WorkOrder.Status.ASSIGNED,
                created_by=coordinator,
                assigned_technician=technician,
                assigned_by=coordinator,
                assigned_at=now - timedelta(days=1),
            )
            wo2.save()
            WorkOrderEvent.objects.create(
                work_order=wo2,
                event_type=WorkOrderEvent.EventType.ASSIGNED,
                from_status="",
                to_status=WorkOrder.Status.ASSIGNED,
                actor=coordinator,
                note=f"Approved and assigned to {technician.username}.",
                occurred_at=wo2.assigned_at,
            )
            scenarios["assigned"] = wo2
        else:
            scenarios["assigned"] = getattr(req2, "work_order", None)

        # -------------------------------------------------------------
        # Scenario 3: In-progress repair
        # -------------------------------------------------------------
        req3, created = self._scenario(
            "3", defaults={
                "title": "Core switch loses its network connection",
                "requester": student,
                "facility": facilities["RUET-CSE-LAB-NET"],
                "asset": assets["switch"],
                "category": m_categories["NETWORKING"],
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.URGENT,
                "description": "The lab loses its network connection intermittently.",
                "status": MaintenanceRequest.Status.SUBMITTED,
                "submitted_at": now - timedelta(days=2),
            },
        )
        if created:
            req3.approve(coordinator)
            wo3 = WorkOrder(
                maintenance_request=req3,
                priority=WorkOrder.Priority.URGENT,
                due_at=now + timedelta(days=1),
                status=WorkOrder.Status.ASSIGNED,
                created_by=coordinator,
                assigned_technician=technician,
                assigned_by=coordinator,
                assigned_at=now - timedelta(days=2),
            )
            wo3.save()
            wo3.start_work(technician)
            wo3.update_work_details(
                technician,
                diagnosis="Port 12 flapping intermittently due to loose RJ45 connector latch.",
                repair_action="Re-terminating patch line and monitoring link error counters.",
                materials_used_note="Cat6 patch cable, 2x RJ45 modular connectors.",
            )

            WorkOrderMaintenanceNote.objects.create(
                work_order=wo3,
                technician=technician,
                note="Re-crimped line; error rates dropped to 0. Performing sustained stress ping.",
            )
            scenarios["in_progress"] = wo3
        else:
            scenarios["in_progress"] = getattr(req3, "work_order", None)

        # -------------------------------------------------------------
        # Scenario 4: Repair awaiting requester verification
        # -------------------------------------------------------------
        req4, created = self._scenario(
            "4", defaults={
                "title": "Hall water pump vibrates during use",
                "requester": student,
                "facility": facilities["RUET-HALL-SI"],
                "asset": assets["pump"],
                "category": m_categories["PLUMBING"],
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.HIGH,
                "description": "Heavy rattling from pump room during morning tank fill cycle.",
                "status": MaintenanceRequest.Status.SUBMITTED,
                "submitted_at": now - timedelta(days=3),
            },
        )
        if created:
            req4.approve(coordinator)
            wo4 = WorkOrder(
                maintenance_request=req4,
                priority=WorkOrder.Priority.HIGH,
                due_at=now + timedelta(days=1),
                status=WorkOrder.Status.ASSIGNED,
                created_by=coordinator,
                assigned_technician=technician,
                assigned_by=coordinator,
                assigned_at=now - timedelta(days=3),
            )
            wo4.save()
            wo4.start_work(technician)
            wo4.update_work_details(
                technician,
                diagnosis="Worn impeller shaft bearing causing mechanical imbalance.",
                repair_action="Replaced deep groove ball bearing and aligned motor coupling.",
                materials_used_note="SKF 6205-2RS bearing, synthetic grease.",
            )

            evidence_file = ContentFile(SAMPLE_PNG_BYTES, name="pump_bearing_replaced.png")
            wo4.submit_resolution(
                technician,
                summary="Replaced defective bearing and ran 2-hour water pumping cycle with normal acoustic profile.",
                evidence_file=evidence_file,
                caption="New bearing installation evidence",
            )
            scenarios["verification_pending"] = wo4
        else:
            scenarios["verification_pending"] = getattr(req4, "work_order", None)

        # -------------------------------------------------------------
        # Scenario 5: Reopened repair
        # -------------------------------------------------------------
        req5, created = self._scenario(
            "5", defaults={
                "title": "Standby generator fails to start",
                "requester": student,
                "facility": facilities["RUET-SUBSTATION"],
                "asset": assets["generator"],
                "category": m_categories["ELECTRICAL"],
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.URGENT,
                "description": "Weekly automated generator crank failed due to low cranking amps.",
                "status": MaintenanceRequest.Status.SUBMITTED,
                "submitted_at": now - timedelta(days=5),
            },
        )
        if created:
            req5.approve(coordinator)
            wo5 = WorkOrder(
                maintenance_request=req5,
                priority=WorkOrder.Priority.URGENT,
                due_at=now + timedelta(days=2),
                status=WorkOrder.Status.ASSIGNED,
                created_by=coordinator,
                assigned_technician=technician,
                assigned_by=coordinator,
                assigned_at=now - timedelta(days=5),
            )
            wo5.save()
            wo5.start_work(technician)
            wo5.update_work_details(
                technician,
                diagnosis="Oxidized terminals and low electrolyte level in lead-acid battery bank.",
                repair_action="Cleaned lead terminals and topped up distilled water.",
                materials_used_note="Distilled water, terminal corrosion inhibitor.",
            )

            evidence_file5 = ContentFile(SAMPLE_PNG_BYTES, name="generator_terminals.png")
            wo5.submit_resolution(
                technician,
                summary="Cleaned battery terminals and verified float charger output.",
                evidence_file=evidence_file5,
                caption="Cleaned battery terminals",
            )
            wo5.verify_resolution(
                student,
                WorkOrderVerification.Outcome.NOT_FIXED,
                comment="Generator still failed load test when tested on Tuesday morning.",
                attempt_id=wo5.resolution_attempts.latest("attempt_number").pk,
            )
            scenarios["reopened"] = wo5
        else:
            scenarios["reopened"] = getattr(req5, "work_order", None)

        # A location-only repair and independent equipment jobs keep the examples reusable.
        for key, title, location, equipment, category, target in (
            ("6", "Water leaking beneath a hall washbasin", "RUET-HALL-AH", None, "PLUMBING", "closed"),
            ("7", "Entrance light flickers", "RUET-AUD", assets["LIGHT"], "ELECTRICAL", "in_progress"),
            ("8", "Ceiling fan makes a scraping sound", "RUET-HALL-AH", assets["FAN"], "ELECTRICAL", "on_hold"),
        ):
            issue, created = self._scenario(key, defaults={
                "title": title, "description": title, "facility": facilities[location], "asset": equipment,
                "category": m_categories[category], "requester": student,
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.NORMAL,
            })
            if created:
                issue.approve(coordinator)
                job = WorkOrder.objects.create(maintenance_request=issue, created_by=coordinator,
                                               priority=WorkOrder.Priority.MEDIUM, due_at=now + timedelta(days=2))
                job.assign(technician, coordinator)
                job.start_work(technician)
                if target == "on_hold":
                    job.place_on_hold(technician, "Waiting for a replacement fan bearing.")
                elif target == "closed":
                    job.update_work_details(technician, diagnosis="Loose drain joint.", repair_action="Replaced the seal.")
                    attempt = job.submit_resolution(technician, summary="Ran the tap and checked the dry joint.",
                                                    evidence_file=ContentFile(SAMPLE_PNG_BYTES, name="washbasin.png"))
                    job.verify_resolution(student, WorkOrderVerification.Outcome.FIXED, attempt_id=attempt.pk)

        return scenarios

    def _write_credentials_file(self, output, credentials):
        """Write synthetic account credentials to a local gitignored file."""
        lines = [
            "# CampusCare v0.11.0 RUET Demonstration Accounts",
            f"# Generated on: {timezone.now().strftime('%Y-%m-%d %H:%M:%S UTC')}",
            "# NOTE: This file is local-only and excluded from Git version control.",
            "",
        ]
        for cred in credentials.values():
            lines.extend([
                f"Username: {cred['username']}",
                f"Role:     {cred['role']}",
                f"Password: {cred['password']}",
                "-" * 40,
            ])

        try:
            output.write("\n".join(lines) + "\n")
            output.flush()
            os.fsync(output.fileno())
        except OSError as error:
            raise CommandError("Credential write failed. Demo transaction rolled back.") from error
