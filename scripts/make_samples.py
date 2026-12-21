"""Generate the bundled synthetic job descriptions and resumes.

All people, companies and contact details below are fictional.
Run:  python scripts/make_samples.py
"""
from pathlib import Path

import docx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent / "app" / "samples"
JOBS, RES = ROOT / "jobs", ROOT / "resumes"

JOB_POSTS = {
    "backend-python-engineer": """Backend Engineer (Python / FastAPI)
We are a B2B SaaS company processing 2M service requests a month. You will build and scale the APIs behind our field-service platform.

What you'll do
- Design and ship REST APIs in Python with FastAPI
- Own PostgreSQL schemas, query performance and Redis caching
- Containerize services with Docker and deploy on AWS
- Write unit tests with pytest and keep CI/CD green

Requirements
- 3+ years of backend development experience
- Strong Python, SQL and PostgreSQL
- Experience with FastAPI, Django or Flask
- Docker and Git in day-to-day work
- Comfortable with system design for scalable systems

Nice to have
- Kubernetes, Kafka or other event streaming
- Exposure to LLMs or NLP features in production
- Terraform""",
    "data-analyst": """Data Analyst, Customer Experience
Help our operations team understand why customers call us and what makes them happy.

Responsibilities
- Build dashboards in Tableau or Power BI for weekly business reviews
- Write SQL against BigQuery to answer ad-hoc questions
- Run A/B testing analysis and explain results to stakeholders
- Automate recurring reports with Python and Pandas

Requirements
- 2+ years in an analytics role
- Advanced SQL and Excel
- Python with Pandas for data wrangling
- Solid statistics and clear communication skills

Preferred
- dbt or Airflow experience
- Google Analytics or Mixpanel""",
    "associate-product-manager": """Associate Product Manager, Service Platform
Own a slice of our CRM used by 400 service coordinators.

What you'll do
- Write PRDs and keep the product roadmap current
- Run user research with coordinators and engineers in the field
- Work in Agile sprints with engineering, using Jira
- Define success metrics and track them in Mixpanel and SQL

Requirements
- 1+ years in product management or a related role
- Strong stakeholder management and written communication skills
- Comfortable querying data with SQL

Nice to have
- Figma for quick mockups
- Exposure to LLMs or AI features
- A/B testing""",
}

RESUMES = {
    "aarav_sharma.txt": """AARAV SHARMA
Bengaluru | aarav.sharma@example.com | +91 98450 11223 | github.com/aarav-dev

Senior Backend Engineer with 6 years of experience building high-throughput Python services.

EXPERIENCE
Senior Backend Engineer, Fieldly Technologies — Mar 2022 – Present
- Built 40+ REST APIs in FastAPI serving 1.2M requests/day with p95 under 120 ms
- Designed PostgreSQL schemas and cut slow-query volume 70% using indexing and Redis caching
- Migrated services to Docker on AWS (ECS, S3, Lambda); set up GitHub Actions CI/CD
- Led a team of 4 engineers; mentored two juniors; ran system design reviews

Backend Engineer, Kirana Cloud — Jul 2019 – Feb 2022
- Developed Django and Flask microservices for order management
- Introduced pytest unit tests, raising coverage from 35% to 82%
- Built Kafka consumers for inventory events

Software Engineer, Infobyte Solutions — Jun 2018 – Jun 2019
- Maintained Python ETL scripts and MySQL reporting

SKILLS
Python, FastAPI, Django, Flask, PostgreSQL, MySQL, Redis, Kafka, Docker, Kubernetes (basic), AWS, Git, Linux, pytest, system design

EDUCATION
B.Tech Computer Science, VIT Vellore, 2014 – 2018
""",
    "priya_nair.txt": """Priya Nair
Pune · priya.nair@example.com · +91 90110 44556

Data Analyst who turns messy operational data into decisions. 3 years of experience in analytics.

WORK
Data Analyst, Homeserve India — Aug 2022 – Present
- Own the CX dashboard in Tableau used in weekly business reviews by 30 managers
- Write SQL on BigQuery to size call drivers; found a 14% repeat-call pocket
- Designed and analysed A/B tests on IVR flows; presented findings to stakeholders
- Automated 6 Excel reports with Python and Pandas, saving 10 hours a week

Junior Analyst, RetailEdge — Jan 2021 – Jul 2022
- Pivot tables and VLOOKUP-heavy Excel models for regional sales
- Built Power BI reports; basic statistics and regression analysis

SKILLS
SQL, BigQuery, Python, Pandas, Excel, Tableau, Power BI, statistics, A/B testing, Google Analytics, communication skills

EDUCATION
B.Sc Statistics, Fergusson College, 2017 – 2020
""",
    "rohan_mehta.txt": """Rohan Mehta
Mumbai | rohan.mehta@example.com

Full-stack developer focused on JavaScript.

EXPERIENCE
Frontend Developer, PixelKart — Jun 2023 – Present
- Built React and Next.js storefront pages, improved Lighthouse score from 61 to 93
- Wrote Node.js (Express.js) APIs backed by MongoDB
- Tailwind CSS design system; Jest unit tests

Intern, WebCraft Studio — Jan 2023 – May 2023
- HTML, CSS and JavaScript landing pages

SKILLS
JavaScript, TypeScript, React, Next.js, Node.js, MongoDB, HTML, CSS, Git, Jest

EDUCATION
B.E. Information Technology, Mumbai University, 2019 – 2023
""",
    "sneha_kulkarni.txt": """Sneha Kulkarni
Hyderabad | sneha.k@example.com | linkedin.com/in/sneha-k-ml

Machine Learning Engineer with 4 years of experience shipping NLP and LLM features to production.

EXPERIENCE
ML Engineer, SupportAI Labs — Apr 2022 – Present
- Built a retrieval augmented generation (RAG) assistant over 80k support articles using a vector database; deflected 22% of tickets
- Served models behind FastAPI on Docker and Kubernetes (EKS) with MLflow tracking
- Fine-tuned transformer models in PyTorch for intent classification (F1 0.91)
- Wrote PostgreSQL queries and SQL feature pipelines

Data Scientist, Analytix — Jul 2020 – Mar 2022
- Churn models with scikit-learn, Pandas and NumPy
- A/B testing analysis and statistics for product teams

SKILLS
Python, PyTorch, scikit-learn, NLP, LLMs, prompt engineering, RAG, FastAPI, Docker, Kubernetes, SQL, PostgreSQL, Git, AWS

EDUCATION
M.Tech Artificial Intelligence, IIIT Hyderabad, 2018 – 2020
""",
    "vikram_iyer.txt": """Vikram Iyer
Chennai | vikram.iyer@example.com | +91 94440 77889

Backend engineer, 8 years of experience in the Java ecosystem.

EXPERIENCE
Lead Engineer, PayNest — Feb 2020 – Present
- Architected Spring Boot microservices handling 3k TPS for UPI payments
- Kafka event streaming, Redis, MySQL; deployed on AWS with Terraform
- Led a team of 7; owned system design and high availability reviews

Software Engineer, Telecore — Jul 2016 – Jan 2020
- Java REST APIs, JUnit, Jenkins CI/CD, Linux

SKILLS
Java, Spring Boot, Microservices, Kafka, Redis, MySQL, AWS, Terraform, Docker, Jenkins, Git, Python (scripting)

EDUCATION
B.E. Electronics, Anna University, 2012 – 2016
""",
    "ananya_gupta.txt": """Ananya Gupta
Gurugram | ananya.gupta@example.com

Associate Product Manager with 2 years of experience in B2B SaaS.

EXPERIENCE
Associate Product Manager, ServiceHub — Jun 2023 – Present
- Wrote 15+ PRDs for the technician scheduling module; maintained the product roadmap
- Ran 30 user interviews and usability testing sessions with field coordinators
- Worked in Agile sprints with 2 engineering squads; managed backlog in Jira
- Defined activation metrics in Mixpanel; pulled data with SQL
- Cross-functional stakeholder management across ops, sales and support

Product Intern, EduBloom — Jan 2023 – May 2023
- Figma wireframes for onboarding; experimentation with A/B tests on signup

SKILLS
Product management, PRD writing, user research, Jira, Agile, SQL, Mixpanel, Figma, written communication

EDUCATION
B.Tech Computer Science, NMIMS, 2019 – 2023
""",
    "kabir_singh.txt": """Kabir Singh
Noida | kabir.singh@example.com | +91 98100 33445

DevOps / Platform engineer, 5 years of experience.

EXPERIENCE
Platform Engineer, CloudNine Retail — May 2021 – Present
- Run 120 services on Kubernetes (GKE and EKS) with Terraform-managed infrastructure
- Built GitHub Actions and GitLab CI pipelines; cut deploy time from 40 to 8 minutes
- Python and Bash automation for incident response; Linux hardening

Systems Engineer, NetOps India — Jun 2019 – Apr 2021
- AWS EC2, S3 and IAM administration; Docker adoption

SKILLS
Kubernetes, Docker, Terraform, AWS, GCP, CI/CD, Linux, Bash, Python, Git, Redis, PostgreSQL (ops)

EDUCATION
B.Tech Information Technology, Amity University, 2015 – 2019
""",
    "meera_joshi.txt": """Meera Joshi
Nagpur | meera.joshi@example.com

Recent Computer Science graduate looking for a backend role.

INTERNSHIP
Backend Intern, StartupForge — Jan 2025 – Jun 2025
- Built Flask REST APIs with SQL (MySQL) for an internal inventory tool
- Wrote pytest unit tests; used Git and GitHub daily

PROJECTS
- Campus Eats: FastAPI + PostgreSQL food ordering app, deployed with Docker
- Resume parser in Python using regex and scikit-learn

SKILLS
Python, Flask, FastAPI, SQL, MySQL, PostgreSQL, Docker, Git, HTML, CSS

EDUCATION
B.Tech Computer Science, RCOEM Nagpur, 2021 – 2025, CGPA 8.6
""",
}

DOCX_RESUME = ("arjun_reddy.docx", [
    "Arjun Reddy",
    "Bengaluru | arjun.reddy@example.com",
    "Data Engineer with 4 years of experience building batch and streaming data pipelines.",
    "EXPERIENCE",
    "Data Engineer, QuickCart — Sep 2021 – Present",
    "Built ETL pipelines in PySpark and Airflow moving 3 TB a day into Snowflake",
    "Modelled marts with dbt; wrote complex SQL; Python data quality checks",
    "Kafka ingestion; Docker-based local stacks; Git and CI/CD",
    "Analyst Engineer, DataPoint — Jul 2020 – Aug 2021",
    "SQL reporting on PostgreSQL, Excel automation, Tableau dashboards",
    "SKILLS",
    "Python, SQL, Spark, Airflow, Snowflake, dbt, Kafka, PostgreSQL, Docker, Git, AWS",
    "EDUCATION",
    "B.Tech Computer Science, JNTU Hyderabad, 2016 – 2020",
])

PDF_RESUME = ("ishita_banerjee.pdf", [
    "Ishita Banerjee",
    "Kolkata | ishita.b@example.com | +91 98300 55667",
    "Python backend developer with 3 years of experience.",
    "",
    "EXPERIENCE",
    "Software Engineer, LedgerLeaf — Jan 2022 – Present",
    "- Built Django REST Framework APIs for invoicing used by 1,200 small businesses",
    "- Cut report load time 60% with PostgreSQL indexing and Redis caching",
    "- Set up Docker Compose environments and AWS S3 storage for 3 services",
    "- Wrote pytest unit tests and GitHub Actions CI/CD; reviewed code on GitHub",
    "Associate Engineer, Brightlabs — Jul 2021 – Dec 2021",
    "- Developed Flask microservices and SQL reporting",
    "",
    "SKILLS",
    "Python, Django, Flask, REST APIs, PostgreSQL, Redis, Docker, AWS, Git, Linux",
    "",
    "EDUCATION",
    "B.Tech Computer Science, Jadavpur University, 2017 – 2021",
])


def main() -> None:
    JOBS.mkdir(parents=True, exist_ok=True)
    RES.mkdir(parents=True, exist_ok=True)
    for slug, text in JOB_POSTS.items():
        (JOBS / f"{slug}.txt").write_text(text, encoding="utf-8")
    for name, text in RESUMES.items():
        (RES / name).write_text(text, encoding="utf-8")

    name, lines = DOCX_RESUME
    d = docx.Document()
    for line in lines:
        d.add_paragraph(line)
    d.save(RES / name)

    name, lines = PDF_RESUME
    c = canvas.Canvas(str(RES / name), pagesize=A4)
    y = 800
    for line in lines:
        c.setFont("Helvetica-Bold" if line.isupper() or line == lines[0] else "Helvetica", 11)
        c.drawString(56, y, line)
        y -= 18
    c.save()

    # A scanned / image-only resume: no extractable text. Exercises the
    # "scanned PDF" guardrail in the demo.
    c = canvas.Canvas(str(RES / "scanned_resume.pdf"), pagesize=A4)
    c.setFillGray(0.85)
    c.rect(56, 600, 480, 180, fill=1, stroke=0)
    c.save()
    print(f"Wrote {len(JOB_POSTS)} jobs and {len(list(RES.iterdir()))} resumes to {ROOT}")


if __name__ == "__main__":
    main()
