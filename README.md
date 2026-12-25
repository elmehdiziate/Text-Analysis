# Shelfmark

A serverless text analysis service on Google Cloud. Upload a few books, and Shelfmark analyses them in parallel, remembers every file it has seen so it never analyses the same one twice, and copies everything into BigQuery every hour so you can compare writing style across the whole library.

Built for the COMM034 Cloud Computing coursework.

**[Watch the demo video](https://youtu.be/1QzMrH9MHlM)** · **[Open the web app](https://webapp-371557000335.europe-west2.run.app)**

![How Shelfmark fits together](docs/architecture.webp)

## What it does

- **Text analysis:** the 50 most common words (stop words excluded), the 30 most common sentence openers, and the mean, median and standard deviation of sentence length. It handles abbreviations like "Mr.", expands contractions, and decides whether "'d" means *had* or *would*.
- **Choose your analyses:** a private HTTP endpoint runs any combination of the three.
- **Parallel batches:** the Flask web app sends each book to its own Cloud Run instance at the same time. 14 books take about 2.7 s instead of 12.8 s.
- **A cache that never forgets:** files are keyed by the SHA-256 hash of their content in Firestore, so a repeat (even under a new name) comes back about 7× faster without being analysed again.
- **A data warehouse:** an incremental pipeline, run hourly by Cloud Scheduler or by hand, MERGEs new records into BigQuery. Thirteen SQL views power a live Library statistics page.
- **Alerts:** Cloud Monitoring emails me if a pipeline run fails.
- **Infrastructure as code:** one `terraform apply` builds the whole system in an empty project, and `terraform destroy` removes it.

## Built with

Python · Flask · Cloud Run functions · Cloud Run · Firestore · BigQuery · Cloud Scheduler · Cloud Monitoring · Cloud Build · Terraform

## Repository layout

```
services/
  text-analyser/   A1, A2, A4: the analysis functions, HTTP endpoint and Firestore cache
  webapp/          A3, A5: the Flask app (parallel uploads and the statistics page)
  pipeline/        A5: Firestore to BigQuery transfer, table schemas and SQL views
infra/             A6: Terraform root module and five child modules
scripts/           benchmarks for parallel speed-up and cache timing
```

## Run the tests

```bash
pip install pytest -r services/text-analyser/requirements.txt -r services/pipeline/requirements.txt -r services/webapp/requirements.txt
pytest services/text-analyser/tests services/pipeline/tests services/webapp/tests
```

The pipeline tests use in-memory fakes of Firestore and BigQuery, so they need no Google Cloud account.

## Deploy it yourself

You need a Google Cloud project with billing enabled, the gcloud CLI and Terraform 1.5 or later.

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # set your project ID and alert email
gcloud auth application-default login
terraform init
terraform apply
```

When it finishes, Terraform prints the web app URL and a command to run the pipeline by hand. Run `terraform destroy` to remove everything again.

Everything scales to zero, so an idle deployment costs nothing. During development the whole system used $0.10 of resources, all of it inside the free tier.

## Author

El Mehdi Ziate