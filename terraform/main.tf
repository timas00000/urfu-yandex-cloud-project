terraform {
  required_version = ">= 1.5.0"
  required_providers {
    yandex = {
      source  = "yandex-cloud/yandex"
      version = "0.259.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.4.0"
    }
  }
}

variable "folder_id" {
  type = string
}
variable "zone" {
  type = string
}
variable "bucket_name" {
  type = string
}
variable "ssh_public_key_path" {
  type = string
}

provider "yandex" {
  folder_id = var.folder_id
  zone      = var.zone
}

resource "yandex_vpc_network" "project_net" {
  name = "urfu-project-network"
}

resource "yandex_vpc_subnet" "project_subnet" {
  name           = "urfu-project-subnet"
  zone           = var.zone
  network_id     = yandex_vpc_network.project_net.id
  v4_cidr_blocks = ["10.10.0.0/24"]
}

resource "yandex_vpc_security_group" "alb_sg" {
  name       = "urfu-alb-sg"
  network_id = yandex_vpc_network.project_net.id
  ingress {
    protocol       = "TCP"
    v4_cidr_blocks = ["0.0.0.0/0"]
    port           = 80
  }
  ingress {
    protocol          = "ANY"
    predefined_target = "loadbalancer_healthchecks"
  }
  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "yandex_vpc_security_group" "vm_sg" {
  name       = "urfu-vm-sg"
  network_id = yandex_vpc_network.project_net.id
  ingress {
    protocol       = "TCP"
    v4_cidr_blocks = ["0.0.0.0/0"]
    port           = 22
  }
  ingress {
    protocol          = "TCP"
    security_group_id = yandex_vpc_security_group.alb_sg.id
    port              = 8000
  }
  ingress {
    protocol          = "ANY"
    predefined_target = "loadbalancer_healthchecks"
  }
  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "yandex_iam_service_account" "backend_sa" {
  name        = "urfu-backend-sa"
  description = "Service account for FastAPI backend to access Serverless YDB"
}

resource "yandex_resourcemanager_folder_iam_member" "backend_ydb_editor" {
  folder_id = var.folder_id
  role      = "ydb.editor"
  member    = "serviceAccount:${yandex_iam_service_account.backend_sa.id}"
}

resource "yandex_ydb_database_serverless" "access_db" {
  name      = "urfu-campus-access-ydb"
  folder_id = var.folder_id

  serverless_database {
    storage_size_limit = 5
  }
}

resource "yandex_storage_bucket" "frontend_bucket" {
  folder_id = var.folder_id
  bucket    = var.bucket_name
  acl       = "public-read"
  website {
    index_document = "index.html"
  }
}

resource "yandex_storage_object" "index_html" {
  bucket       = yandex_storage_bucket.frontend_bucket.id
  key          = "index.html"
  source       = "${path.module}/../frontend/index.html"
  content_type = "text/html; charset=utf-8"
  acl          = "public-read"
}

resource "yandex_storage_object" "style_css" {
  bucket       = yandex_storage_bucket.frontend_bucket.id
  key          = "style.css"
  source       = "${path.module}/../frontend/style.css"
  content_type = "text/css; charset=utf-8"
  acl          = "public-read"
}

resource "yandex_storage_object" "app_js" {
  bucket       = yandex_storage_bucket.frontend_bucket.id
  key          = "app.js"
  source       = "${path.module}/../frontend/app.js"
  content_type = "application/javascript; charset=utf-8"
  acl          = "public-read"
}

data "archive_file" "function_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../function"
  output_path = "${path.module}/function.zip"
}

resource "yandex_function" "task_logger" {
  name              = "urfu-task-logger"
  user_hash         = data.archive_file.function_zip.output_base64sha256
  runtime           = "python312"
  entrypoint        = "index.handler"
  memory            = 128
  execution_timeout = 10
  content {
    zip_filename = data.archive_file.function_zip.output_path
  }
}

resource "yandex_function_iam_binding" "public_invoker" {
  function_id = yandex_function.task_logger.id
  role        = "serverless.functions.invoker"
  members     = ["system:allUsers"]
}

data "yandex_compute_image" "ubuntu" {
  family    = "ubuntu-2404-lts"
  folder_id = "standard-images"
}

resource "yandex_compute_instance" "backend_vm" {
  name               = "urfu-backend-vm"
  zone               = var.zone
  platform_id        = "standard-v3"
  service_account_id = yandex_iam_service_account.backend_sa.id

  resources {
    cores         = 2
    memory        = 4
    core_fraction = 100
  }

  boot_disk {
    initialize_params {
      image_id = data.yandex_compute_image.ubuntu.id
      size     = 15
      type     = "network-ssd"
    }
  }

  network_interface {
    subnet_id          = yandex_vpc_subnet.project_subnet.id
    security_group_ids = [yandex_vpc_security_group.vm_sg.id]
    nat                = true
  }

  metadata = {
    user-data = templatefile("${path.module}/cloud-init.yaml.tftpl",
      {
        ssh_public_key   = trimspace(file(pathexpand(var.ssh_public_key_path)))
        requirements_b64 = filebase64("${path.module}/../backend/requirements.txt")
        main_py_b64      = filebase64("${path.module}/../backend/main.py")
        function_url     = "https://functions.yandexcloud.net/${yandex_function.task_logger.id}"
        ydb_endpoint     = yandex_ydb_database_serverless.access_db.ydb_api_endpoint
        ydb_database     = yandex_ydb_database_serverless.access_db.database_path
    })
  }
}

resource "yandex_alb_target_group" "backend_tg" {
  name = "urfu-backend-tg"
  target {
    subnet_id  = yandex_vpc_subnet.project_subnet.id
    ip_address = yandex_compute_instance.backend_vm.network_interface[0].ip_address
  }
}

resource "yandex_alb_backend_group" "backend_bg" {
  name = "urfu-backend-bg"
  http_backend {
    name             = "fastapi-backend"
    weight           = 1
    port             = 8000
    target_group_ids = [yandex_alb_target_group.backend_tg.id]
    healthcheck {
      timeout             = "2s"
      interval            = "5s"
      healthy_threshold   = 2
      unhealthy_threshold = 3
      http_healthcheck {
        path = "/health"
      }
    }
  }
}

resource "yandex_alb_http_router" "project_router" {
  name = "urfu-http-router"
}

resource "yandex_alb_virtual_host" "project_vhost" {
  name           = "urfu-virtual-host"
  http_router_id = yandex_alb_http_router.project_router.id

  route {
    name = "api-route"
    http_route {
      http_match {
        path {
          prefix = "/api/"
        }
      }
      http_route_action {
        backend_group_id = yandex_alb_backend_group.backend_bg.id
      }
    }
  }
}

resource "yandex_alb_load_balancer" "project_alb" {
  name               = "urfu-project-alb"
  network_id         = yandex_vpc_network.project_net.id
  security_group_ids = [yandex_vpc_security_group.alb_sg.id]

  allocation_policy {
    location {
      zone_id   = var.zone
      subnet_id = yandex_vpc_subnet.project_subnet.id
    }
  }

  listener {
    name = "http-listener"
    endpoint {
      address {
        external_ipv4_address {}
      }
      ports = [80]
    }
    http {
      handler {
        http_router_id = yandex_alb_http_router.project_router.id
      }
    }
  }
}

output "alb_public_ip" {
  value = yandex_alb_load_balancer.project_alb.listener[0].endpoint[0].address[0].external_ipv4_address[0].address
}

output "vm_public_ip" {
  value = yandex_compute_instance.backend_vm.network_interface[0].nat_ip_address
}

output "function_id" {
  value = yandex_function.task_logger.id
}

output "ydb_endpoint" {
  value = yandex_ydb_database_serverless.access_db.ydb_api_endpoint
}

output "ydb_database" {
  value = yandex_ydb_database_serverless.access_db.database_path
}
