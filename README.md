# TravelGo — Cloud-Based Travel Booking Platform

TravelGo is a modern, cloud-based travel booking web application built with **Python Flask**, **HTML/CSS/JavaScript**, and **AWS (Amazon DynamoDB, Amazon SNS, AWS IAM, and Amazon EC2)** via **Boto3**.

---

## 1. Folder Structure

```text
travelgo/
├── app.py                  # Python Flask backend + Boto3 AWS integration
├── requirements.txt        # Python dependencies (Flask, boto3, Werkzeug)
├── README.md               # Complete project & AWS deployment documentation
└── templates/              # All HTML files (with embedded CSS & JavaScript)
    ├── index.html          # Home page, search bar, featured destinations
    ├── listings.html       # Browse & filter flights, hotels, and packages
    ├── booking.html        # Trip booking form with live price calculation
    ├── my_bookings.html    # View & cancel bookings by email
    └── login.html          # User sign-in & registration
```

> **Note:** No `static/` folder is used; all CSS and JavaScript are embedded directly inside the HTML templates.

---

## 2. DynamoDB Database Design

TravelGo uses **3 Amazon DynamoDB tables**:

| Table Name | Partition Key (Type) | Key Attributes | Purpose |
| :--- | :--- | :--- | :--- |
| `TravelGo_Users` | `email` (String) | `name`, `password_hash`, `created_at` | Stores registered user accounts |
| `TravelGo_Packages` | `package_id` (String) | `title`, `destination`, `category`, `duration`, `price`, `rating`, `image_url`, `description` | Stores flights, hotels, and holiday packages |
| `TravelGo_Bookings` | `booking_id` (String) | `user_email`, `full_name`, `package_id`, `package_title`, `destination`, `travel_date`, `travelers`, `total_price`, `special_requests`, `status`, `created_at` | Stores customer reservations & statuses |

### How to Create the Tables Manually in AWS Console

1. Sign in to the **AWS Management Console** and open **Amazon DynamoDB**.
2. Click **Create table** and repeat for each table below:
   - **Table 1:**
     - **Table name:** `TravelGo_Users`
     - **Partition key:** `email` (Type: `String`)
     - Leave **Sort key** empty.
     - **Table settings:** Default settings (On-demand capacity recommended for beginners).
     - Click **Create table**.
   - **Table 2:**
     - **Table name:** `TravelGo_Packages`
     - **Partition key:** `package_id` (Type: `String`)
     - Click **Create table**.
     - *(Note: `app.py` automatically seeds `TravelGo_Packages` with 6 sample destinations on first scan if the table is empty.)*
   - **Table 3:**
     - **Table name:** `TravelGo_Bookings`
     - **Partition key:** `booking_id` (Type: `String`)
     - Click **Create table**.

---

## 3. AWS IAM Setup

To allow `app.py` to access DynamoDB and SNS securely:

1. Open **AWS IAM** in the AWS Console.
2. Go to **Roles** → **Create role** (for EC2 deployment) or **Users** → **Create user** (for local testing).
3. Attach the following permissions:
   - `AmazonDynamoDBFullAccess` (or a custom policy scoped to `TravelGo_*` tables)
   - `AmazonSNSFullAccess` (or `sns:Publish` on your TravelGo SNS topic)
4. If deploying on **Amazon EC2**, attach this IAM Role directly to your EC2 instance (**Actions → Security → Modify IAM role**).

---

## 4. Amazon SNS Setup (Booking Notifications)

1. Open **Amazon SNS** in the AWS Console.
2. Click **Topics** → **Create topic**.
   - **Type:** Standard
   - **Name:** `TravelGoBookingAlerts`
3. Copy the **Topic ARN** (e.g., `arn:aws:sns:us-east-1:123456789012:TravelGoBookingAlerts`).
4. Click **Create subscription**:
   - **Protocol:** Email
   - **Endpoint:** Your email address
5. Confirm the subscription from your email inbox.
6. Set the `SNS_TOPIC_ARN` environment variable before running `app.py`.

---

## 5. Local Development & Testing

`app.py` includes a built-in **local fallback mode** so you can run and test the entire website locally even before connecting AWS.

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run in local demo mode (no AWS credentials required)
# Windows PowerShell:
$env:USE_LOCAL_DB="true"
python app.py

# Linux / macOS:
USE_LOCAL_DB=true python app.py
```

Open your browser to `http://127.0.0.1:5000`.

---

## 6. Amazon EC2 Deployment Guide

1. Launch an **Ubuntu 22.04 / Amazon Linux 2023** EC2 instance (`t2.micro` or `t3.micro`).
2. Configure **Security Group** inbound rules:
   - Allow **SSH (22)** from your IP
   - Allow **Custom TCP (5000)** or **HTTP (80)** from `0.0.0.0/0`
3. Attach your **IAM Role** (with DynamoDB + SNS permissions) to the EC2 instance.
4. SSH into the instance and run:

```bash
sudo apt update && sudo apt install -y python3-pip git
git clone <your-repo-url> travelgo
cd travelgo
pip3 install -r requirements.txt

export AWS_REGION="us-east-1"
export SNS_TOPIC_ARN="arn:aws:sns:us-east-1:YOUR_ACCOUNT_ID:TravelGoBookingAlerts"
export FLASK_SECRET_KEY="your-secure-random-secret"

python3 app.py
```

5. Visit `http://<EC2-PUBLIC-IP>:5000` in your browser, or check `/health` for health status.

updated by Bharathi
