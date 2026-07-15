-- Eye Disease Detection Database Schema
-- Created for organizing patient data, retinal images, AI models, and grading results

-- Table: Patient
-- -----------------------------------------------------
CREATE TABLE Patient (
    patient_ID INT PRIMARY KEY,
    First_Name VARCHAR(100),
    Last_Name VARCHAR(100),
    Email VARCHAR(100),
    Password VARCHAR(255),
    Gender VARCHAR(10),
    Date_of_Birth DATE,
    Contact_Info VARCHAR(255),
    Medical_History TEXT,
    Eye_Center VARCHAR(255),
    Notes TEXT
);

-- -----------------------------------------------------
-- Table: Retinal_Image
-- -----------------------------------------------------
CREATE TABLE Retinal_Image (
    Image_ID INT PRIMARY KEY,
    Image_path VARCHAR(255),
    Date_Captured DATETIME,
    patient_ID INT,
    Capture_Device VARCHAR(255),
    FOREIGN KEY (patient_ID) REFERENCES Patient(patient_ID)
);

-- -----------------------------------------------------
-- Table: AI_Model
-- -----------------------------------------------------
CREATE TABLE AI_Model (
    Model_ID INT PRIMARY KEY,
    Model_Name VARCHAR(255),
    Version VARCHAR(50),
    Developer VARCHAR(255),
    Training_Data_Source TEXT,
    Accuracy DECIMAL(5,2),
    Last_Updated DATE,
    Algorithm TEXT
);

-- -----------------------------------------------------
-- Table: AI_Grading
-- -----------------------------------------------------
CREATE TABLE AI_Grading (
    AI_Grading_ID INT PRIMARY KEY,
    DR_Grade VARCHAR(50),
    Confidence_Score DECIMAL(5,2),
    Grading_Date DATETIME,
    Image_ID INT,
    Model_ID INT,
    FOREIGN KEY (Image_ID) REFERENCES Retinal_Image(Image_ID),
    FOREIGN KEY (Model_ID) REFERENCES AI_Model(Model_ID)
);
