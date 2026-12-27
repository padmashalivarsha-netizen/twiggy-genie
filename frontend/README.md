# 🍽️ Twiggy Genie – AI-Powered Food Ordering Assistant

Twiggy Genie is an AI-powered food ordering application that helps users discover restaurants, explore menus, manage their carts, and place and track food orders through a conversational AI assistant.

## 🚀 Features

- **Restaurant Discovery:** Search and explore restaurants by city, cuisine, and ratings.
- **Menu Browsing:** View restaurant menus and dish details.
- **AI Food Assistant:** Interact with Genie using natural language.
- **Cart Management:** Add dishes, remove items, and clear the cart.
- **Order Preview:** Review order details and total price before placing an order.
- **Order Placement:** Place food orders through the application.
- **Order Tracking:** Check the latest order status.
- **Order Cancellation:** Cancel eligible orders within the allowed cancellation window.
- **Food Preferences:** Support dietary preferences and allergen-related filtering.
- **PDF Menu:** Download restaurant menus where available.

## 🛠️ Technologies Used

**Frontend**
- React.js
- Vite
- JavaScript
- CSS

**Backend**
- Python
- FastAPI
- SQLAlchemy
- PostgreSQL

**AI Integration**
- Groq API
- LangChain
- Model Context Protocol (MCP)

## 📁 Project Structure

```text
twiggy-genie/
│
├── backend/
│   ├── main.py
│   ├── agent.py
│   ├── models.py
│   ├── database.py
│   ├── mcp_server.py
│   ├── chat_memory.py
│   ├── restaurants.py
│   ├── menu.py
│   ├── cart.py
│   ├── orders.py
│   └── preferences.py
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.js
│
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone <your-github-repository-url>
cd twiggy-genie
```

### 2. Backend Setup

```bash
python -m venv .venv
```

Activate the virtual environment on Windows:

```powershell
.venv\Scripts\activate
```

Install the backend dependencies using your project dependency file.

Configure the required environment variables, including database and Groq API credentials.

Start the backend:

```bash
python -m uvicorn backend.main:app --reload
```

Backend API documentation:

`http://127.0.0.1:8000/docs`

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open:

`http://localhost:5173`

## 🧪 Testing

The application has been tested for:

- Restaurant discovery
- Menu browsing
- Cart operations
- Order preview and placement
- Order tracking
- Order cancellation eligibility
- Frontend and backend integration
- Production frontend build

## 🎯 Project Objective

The objective of Twiggy Genie is to simplify food ordering through an intelligent conversational assistant, combining restaurant discovery, personalized food exploration, cart management, and order processing in one application.

## 👩‍💻 Project

**Project Name:** Twiggy Genie  
**Category:** AI-Powered Food Ordering Application  
**Frontend:** React  
**Backend:** FastAPI  
**Database:** PostgreSQL