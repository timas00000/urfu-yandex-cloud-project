# Облачный менеджер задач (Учебный проект УрФУ — Yandex Cloud)

Веб-приложение для управления списком задач (CRUD), развёрнутое в облачной инфраструктуре **Yandex Cloud** с использованием **Terraform**, **Cloud-init**, **Cloud Functions** и **Monium**.

## Стек технологий
- **Frontend:** HTML5, CSS3, Vanilla JS (размещён в Yandex Object Storage)
- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLite (запущен на ВМ в Compute Cloud через systemd)
- **Балансировщик и сеть:** Application Load Balancer (ALB), VPC, Security Groups (`urfu-alb-sg`, `urfu-vm-sg`)
- **Serverless:** Yandex Cloud Functions (Python 3.12) для логирования событий создания задач
- **Наблюдаемость:** Yandex Monium (дашборд `urfu-project-dashboard` и алерт `urfu-alb-alert`)

## Запуск проекта
1. Перейдите в каталог `terraform/`.
2. Заполните `terraform.tfvars` (`folder_id`, `zone`, `bucket_name`, `ssh_public_key_path`).
3. Выполните `export YC_TOKEN=$(yc iam create-token)`, затем `terraform init` и `terraform apply -auto-approve`.
