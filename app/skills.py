"""Skill taxonomy: canonical name -> aliases.

Aliases are matched case-insensitively on word boundaries, so "Postgres",
"PostgreSQL" and "psql" all map to the same canonical skill. Ambiguous
one-letter or common-word skills (Go, R, C) are only matched through
unambiguous aliases such as "golang" or "r programming".
"""

SKILLS: dict[str, list[str]] = {
    # Languages
    "Python": ["python", "python3"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js", "es6"],
    "TypeScript": ["typescript"],
    "Go": ["golang", "go lang"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp", ".net", "dotnet"],
    "R": ["r programming", "rstudio", "tidyverse"],
    "SQL": ["sql", "t-sql", "pl/sql"],
    "Kotlin": ["kotlin"],
    "Swift": ["swift"],
    "Scala": ["scala"],
    "Rust": ["rust"],
    # Backend / web
    "FastAPI": ["fastapi", "fast api"],
    "Django": ["django"],
    "Flask": ["flask"],
    "Node.js": ["node.js", "nodejs", "node js", "express.js", "expressjs"],
    "Spring Boot": ["spring boot", "springboot", "spring framework"],
    "REST APIs": ["rest api", "rest apis", "restful", "rest services"],
    "GraphQL": ["graphql"],
    "Microservices": ["microservices", "microservice", "service-oriented"],
    "React": ["react", "react.js", "reactjs"],
    "Next.js": ["next.js", "nextjs"],
    "Vue": ["vue", "vue.js", "vuejs"],
    "HTML/CSS": ["html", "css", "tailwind", "sass"],
    # Data stores
    "PostgreSQL": ["postgresql", "postgres", "psql"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "opensearch"],
    "BigQuery": ["bigquery"],
    "Snowflake": ["snowflake"],
    # Cloud / DevOps
    "AWS": ["aws", "amazon web services", "ec2", "s3", "lambda"],
    "GCP": ["gcp", "google cloud"],
    "Azure": ["azure"],
    "Docker": ["docker", "containerization", "containerised", "containerized"],
    "Kubernetes": ["kubernetes", "k8s", "eks", "gke"],
    "Terraform": ["terraform"],
    "CI/CD": ["ci/cd", "cicd", "github actions", "jenkins", "gitlab ci", "continuous integration"],
    "Linux": ["linux", "unix", "bash", "shell scripting"],
    "Git": ["git", "github", "gitlab", "bitbucket"],
    "Kafka": ["kafka"],
    "Airflow": ["airflow"],
    "Spark": ["spark", "pyspark"],
    # Data / ML
    "Machine Learning": ["machine learning", "ml models", "ml model"],
    "Deep Learning": ["deep learning", "neural network", "neural networks"],
    "NLP": ["nlp", "natural language processing"],
    "LLMs": ["llm", "llms", "large language model", "large language models", "gpt", "prompt engineering"],
    "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation", "vector database", "vector db"],
    "Computer Vision": ["computer vision", "opencv"],
    "PyTorch": ["pytorch", "torch"],
    "TensorFlow": ["tensorflow", "keras"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Statistics": ["statistics", "statistical analysis", "hypothesis testing", "regression analysis"],
    "A/B Testing": ["a/b testing", "a/b tests", "ab testing", "experimentation"],
    "Data Visualization": ["data visualization", "data visualisation", "matplotlib", "seaborn", "plotly"],
    "Tableau": ["tableau"],
    "Power BI": ["power bi", "powerbi"],
    "Excel": ["excel", "spreadsheets", "vlookup", "pivot tables"],
    "ETL": ["etl", "elt", "data pipelines", "data pipeline"],
    "dbt": ["dbt"],
    "MLOps": ["mlops", "mlflow", "model deployment"],
    # Testing / quality
    "Unit Testing": ["unit testing", "unit tests", "pytest", "junit", "jest", "tdd"],
    # Product / business
    "Product Management": ["product management", "product manager", "product roadmap", "roadmapping"],
    "Agile": ["agile", "scrum", "kanban", "sprint planning"],
    "Jira": ["jira"],
    "User Research": ["user research", "user interviews", "usability testing"],
    "PRD Writing": ["prd", "prds", "product requirements", "requirement documents"],
    "Stakeholder Management": ["stakeholder management", "stakeholders", "cross-functional"],
    "Figma": ["figma"],
    "Google Analytics": ["google analytics", "ga4", "mixpanel", "amplitude"],
    "SEO": ["seo", "search engine optimization"],
    "Communication": ["communication skills", "presentation skills", "written communication"],
    "Leadership": ["team lead", "led a team", "mentored", "mentoring", "people management"],
    "System Design": ["system design", "distributed systems", "scalable systems", "high availability"],
}


# A skill counts as present when any of these more specific skills is present
# (someone who writes PostgreSQL queries knows SQL).
IMPLIED_BY: dict[str, list[str]] = {
    "SQL": ["PostgreSQL", "MySQL", "BigQuery", "Snowflake"],
    "Machine Learning": ["Deep Learning", "scikit-learn", "PyTorch", "TensorFlow"],
    "Deep Learning": ["PyTorch", "TensorFlow"],
    "Docker": ["Kubernetes"],
}
