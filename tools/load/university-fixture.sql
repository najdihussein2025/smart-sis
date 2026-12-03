-- Run once against a separately seeded SmartSisReleasePerf* SQL Server database.
-- Accounts use the same simulated password as the standard dev seed.
SET QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;
SET NOCOUNT ON;
IF DB_NAME() NOT LIKE 'SmartSisReleasePerf%'
    THROW 50001, 'Select a dedicated SmartSisReleasePerf database.', 1;
IF EXISTS (SELECT 1 FROM Users WHERE UniversityId BETWEEN 4100001 AND 4105000)
    THROW 50002, 'Load accounts already exist. Reuse the populated database or select a new test database.', 1;

BEGIN TRANSACTION;
DECLARE @now datetime2 = SYSUTCDATETIME(), @count int = 5000;
DECLARE @hash nvarchar(100) = (SELECT PasswordHash FROM Users WHERE UniversityId = 3001);
IF @hash IS NULL THROW 50003, 'Start the API with development seeding first.', 1;

SELECT TOP (@count) ROW_NUMBER() OVER (ORDER BY a.object_id, b.object_id) AS n
INTO #numbers FROM sys.all_objects a CROSS JOIN sys.all_objects b;
INSERT INTO Users (UniversityId, Email, PasswordHash, Role, FullName, IsActive, CreatedAt, UpdatedAt)
SELECT 4100000+n, CONCAT('load',4100000+n,'@smartsis.local'), @hash, 'Student',
       CONCAT('Load Student ',4100000+n), 1, @now, @now FROM #numbers;
SELECT u.Id, (n.n-1)/30 AS cohort INTO #students
FROM #numbers n JOIN Users u ON u.UniversityId=4100000+n.n;
INSERT INTO Students (UserId, MajorId, CampusId, EnrollmentDate, CreatedAt, UpdatedAt)
SELECT l.Id, s.MajorId, s.CampusId, '2025-01-01', @now, @now
FROM #students l CROSS JOIN (SELECT s.MajorId,s.CampusId FROM Students s JOIN Users u ON s.UserId=u.Id WHERE u.UniversityId=3001) s;

INSERT INTO Terms (Name,StartDate,EndDate,EnrollStart,EnrollEnd,AddDropStart,AddDropEnd,IsCurrent,CreatedAt,UpdatedAt)
VALUES ('Load history','2025-01-01','2025-05-30','2024-12-01','2024-12-15','2024-12-16','2025-01-15',0,@now,@now);
DECLARE @term int = SCOPE_IDENTITY(), @instructor int = (SELECT Id FROM Users WHERE UniversityId=2001);
SELECT TOP (5) Id INTO #courses FROM Courses ORDER BY Id;
INSERT INTO Sections (CourseId, TermId, SectionCode, InstructorId, Capacity, CreatedAt, UpdatedAt)
SELECT c.Id, @term, CONCAT('L',g.cohort), @instructor, 30, @now, @now
FROM #courses c CROSS JOIN (SELECT DISTINCT cohort FROM #students) g;
INSERT INTO GradeComponents (CourseId,TermId,Name,MaxGrade,Weight,CreatedAt,UpdatedAt)
SELECT c.Id, @term, v.name, 100, v.weight, @now, @now
FROM #courses c CROSS JOIN (VALUES ('Midterm',40),('Final',60)) v(name,weight);
INSERT INTO Enrollments (StudentId,SectionId,Status,FinalPct,LetterGrade,GradePoints,CountsInGpa,EnrolledAt,CreatedAt,UpdatedAt)
SELECT s.Id, sec.Id, 'Completed', 80, 'B', 3, 1, '2025-01-01', @now, @now
FROM #students s JOIN Sections sec ON sec.TermId=@term AND sec.SectionCode=CONCAT('L',s.cohort);
INSERT INTO StudentGrades (EnrollmentId,ComponentId,Score,GradedBy,GradedAt,CreatedAt,UpdatedAt)
SELECT e.Id, c.Id, 80, @instructor, @now, @now, @now
FROM Enrollments e JOIN Sections s ON s.Id=e.SectionId
JOIN GradeComponents c ON c.CourseId=s.CourseId AND c.TermId=s.TermId WHERE s.TermId=@term;
INSERT INTO Charges (StudentId,TermId,PaymentTypeId,Title,Amount,DueDate,Status,CreatedAt,UpdatedAt)
SELECT s.Id, @term, (SELECT MIN(Id) FROM PaymentTypes), 'Load tuition', 150, '2025-02-01', 'Pending', @now, @now FROM #students s;
COMMIT;
SELECT (SELECT COUNT(*) FROM #students) AS Students,
       (SELECT COUNT(*) FROM Enrollments e JOIN Sections s ON s.Id=e.SectionId WHERE s.TermId=@term) AS Enrollments,
       (SELECT COUNT(*) FROM StudentGrades g JOIN GradeComponents c ON c.Id=g.ComponentId WHERE c.TermId=@term) AS Scores;
