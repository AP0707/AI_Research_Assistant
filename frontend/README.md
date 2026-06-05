# Frontend - Multi-Agent Research Assistant

This is the frontend component of the Multi-Agent Research Assistant, providing a responsive React-based user interface to interact with the backend AI pipeline. It allows users to upload documents, input web links, and submit queries to generate structured research reports. The application is built using React 19 and Vite for fast development and optimal performance.

## Step-by-Step Guide to Run the Application

Follow these detailed steps to set up and run the frontend application locally on your machine.

### Prerequisites

- **Node.js**: Ensure you have Node.js installed (version 18 or higher is recommended).
- **NPM**: Node Package Manager, which is installed automatically alongside Node.js.

### 1. Open the Terminal

Open your terminal or command prompt and ensure you are inside the `frontend` directory of the project.

### 2. Install Dependencies

Before running the application, you need to install all the required packages listed in the `package.json` file. Run the following command:

```bash
npm install
```
This process might take a few moments to download and configure the dependencies.

### 3. Configure the API Connection

The frontend needs to communicate with the backend server. By default, it is configured to send API requests to `http://localhost:8000`. Ensure your FastAPI backend is running locally on that port so the frontend can function correctly.

### 4. Start the Development Server

Once the installation is complete, start the Vite local development server by running:

```bash
npm run dev
```

### 5. Access the Web Interface

After starting the server, your terminal will display a local address. Open your web browser and navigate to:

```
http://localhost:5173
```

You should now see the application interface. The development server supports hot-module replacement (HMR), meaning any code changes you save will instantly update in the browser without requiring a manual refresh.

### 6. Build for Production (Optional)

If you ever need to prepare the frontend for a production deployment, use the build command:

```bash
npm run build
```
This will compile and optimize the React code into static files located in the `dist` folder, which can be hosted on any standard web server.
