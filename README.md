# Облачный менеджер задач (Проект УрФУ — Yandex Cloud)

Веб-приложение (CRUD) для управления задачами, развёрнутое в **Yandex Cloud** с использованием **Terraform**, **Cloud-init**, **Object Storage**, **Application Load Balancer**, **Cloud Functions** и **Monium**.

## Демо-стенд

• Рабочий сайт (Frontend в Yandex Object Storage): http://urfu-task-app-2026-b1gu64k1.website.yandexcloud.net

### Схема работы проекта

1. Пользователь открывает статический интерфейс из Yandex Object Storage.
2. Фронтенд отправляет запросы на Application Load Balancer (ALB).
3. Балансировщик перенаправляет трафик на ВМ в Compute Cloud (Ubuntu 24.04), где запущен бэкенд на Python FastAPI + SQLite.
4. При изменении задач бэкенд вызывает Cloud Functions для логирования, а метрики собираются в Monium.
   
## Стек технологий и версии
- **Frontend:** HTML5, CSS3 (`style.css`), Vanilla JavaScript (`app.js`) — хостинг статики в Yandex Object Storage с явными MIME-типами.
- **Backend:** Python `3.12`, FastAPI `0.115.6`, Uvicorn `0.34.0`, Pydantic `2.10.4`, httpx `0.28.1`, SQLite `3`.
- **Инфраструктура (IaC):** Terraform `>= 1.5.0`, провайдер `yandex-cloud/yandex` `0.259.0`, `hashicorp/archive` `>= 2.4.0`, Cloud-init (Ubuntu 24.04 LTS).
- **Облачные сервисы:** Compute Cloud, VPC (сети и Security Groups), Application Load Balancer, Object Storage, Cloud Functions (Python 3.12), Monium.

## Запуск проекта в новом окружении
1. Перейдите в каталог `terraform/`.
2. Создайте `terraform.tfvars` с параметрами: `folder_id`, `zone`, `bucket_name`, `ssh_public_key_path`.
3. Выполните `export YC_TOKEN=$(yc iam create-token)`.
4. Проверьте и разверните конфигурацию:
   ```bash
   terraform init
   terraform validate
   terraform plan
   terraform apply
   ```
