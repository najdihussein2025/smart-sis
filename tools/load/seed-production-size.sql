-- T84: production-size simulated data (SR-23) for a THROW-AWAY database (never the dev or e2e one).
-- Run after the API has made the schema + dev seed once (dotnet run with ConnectionStrings__Sis pointing at it).
--   5,000 students, 100 courses x 3 sections = 300 sections in the current term, 25,000 enrollments (5 per student),
--   5,000 charges (a third part-paid), 15,000 notifications.
-- Students log in with the dev password: the hash is copied from seeded student 3001.
SET NOCOUNT ON;
DECLARE @now datetime2 = SYSUTCDATETIME();
DECLARE @hash nvarchar(100) = (SELECT PasswordHash FROM Users WHERE UniversityId = 3001);
DECLARE @term int = (SELECT TOP 1 Id FROM Terms WHERE IsCurrent = 1);
DECLARE @major int = (SELECT MajorId FROM Students WHERE UserId = (SELECT Id FROM Users WHERE UniversityId = 3001));
DECLARE @campus int = (SELECT TOP 1 Id FROM Campuses ORDER BY Id);
DECLARE @dept int = (SELECT TOP 1 Id FROM Departments ORDER BY Id);
DECLARE @ptype int = (SELECT TOP 1 Id FROM PaymentTypes ORDER BY Id);
DECLARE @admin int = (SELECT Id FROM Users WHERE UniversityId = 1001);
IF EXISTS (SELECT 1 FROM Users WHERE UniversityId = 4200001) THROW 50000, 'Already seeded.', 1;

;WITH n AS (SELECT TOP (5000) ROW_NUMBER() OVER (ORDER BY (SELECT 1)) AS i FROM sys.all_objects a CROSS JOIN sys.all_objects b)
INSERT Users (UniversityId, Email, PasswordHash, Role, FullName, IsActive, CreatedAt, UpdatedAt)
SELECT 4200000 + i, CONCAT('prod', 4200000 + i, '@smartsis.local'), @hash, 'Student', CONCAT('Prod Student ', 4200000 + i), 1, @now, @now FROM n;

INSERT Students (UserId, MajorId, CampusId, EnrollmentDate, CreatedAt, UpdatedAt)
SELECT Id, @major, @campus, '2025-09-01', @now, @now FROM Users WHERE UniversityId BETWEEN 4200001 AND 4205000;

;WITH n AS (SELECT TOP (100) ROW_NUMBER() OVER (ORDER BY (SELECT 1)) AS i FROM sys.all_objects)
INSERT Courses (Code, Name, Credits, Description, DepartmentId, CreatedAt, UpdatedAt)
SELECT CONCAT('PRD ', 100 + i), CONCAT('Production size course ', i), 3, 'Simulated course for the load test.', @dept, @now, @now FROM n;

INSERT MajorCourses (MajorId, CourseId, Type, CreatedAt, UpdatedAt)
SELECT @major, Id, CASE WHEN Id % 4 = 0 THEN 'Elective' ELSE 'Major' END, @now, @now FROM Courses WHERE Code LIKE 'PRD %';

DECLARE @room1 int = (SELECT MIN(Id) FROM Rooms);
INSERT Sections (CourseId, TermId, SectionCode, InstructorId, Capacity, CreatedAt, UpdatedAt)
SELECT c.Id, @term, s.code, NULL, 100, @now, @now FROM Courses c CROSS JOIN (VALUES ('A'),('B'),('C')) s(code) WHERE c.Code LIKE 'PRD %';

INSERT SectionMeetings (SectionId, DayOfWeek, StartTime, EndTime, RoomId, Type, CreatedAt, UpdatedAt)
SELECT x.Id, 1 + (x.rn % 5), DATEADD(HOUR, 8 + (x.rn % 8), CAST('00:00' AS time)), DATEADD(MINUTE, 50, DATEADD(HOUR, 8 + (x.rn % 8), CAST('00:00' AS time))), @room1, 'Lecture', @now, @now
FROM (SELECT s.Id, ROW_NUMBER() OVER (ORDER BY s.Id) - 1 AS rn FROM Sections s JOIN Courses c ON c.Id = s.CourseId WHERE c.Code LIKE 'PRD %') x;

-- 5 sections per student, spread evenly over the 300 sections (j * 61 is distinct mod 300, so no repeated pair).
;WITH sec AS (SELECT s.Id, ROW_NUMBER() OVER (ORDER BY s.Id) - 1 AS rn FROM Sections s JOIN Courses c ON c.Id = s.CourseId WHERE c.Code LIKE 'PRD %'),
stu AS (SELECT u.Id, ROW_NUMBER() OVER (ORDER BY u.Id) - 1 AS k FROM Users u WHERE u.UniversityId BETWEEN 4200001 AND 4205000),
j AS (SELECT 0 AS j UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4)
INSERT Enrollments (StudentId, SectionId, Status, CountsInGpa, EnrolledAt, CreatedAt, UpdatedAt)
SELECT stu.Id, sec.Id, 'Enrolled', 1, @now, @now, @now FROM stu CROSS JOIN j JOIN sec ON sec.rn = (stu.k * 7 + j.j * 61) % 300;

INSERT Charges (StudentId, TermId, PaymentTypeId, Title, Amount, DueDate, Status, CreatedAt, UpdatedAt)
SELECT Id, @term, @ptype, 'Production size tuition', 4500, '2027-01-15', CASE WHEN Id % 3 = 0 THEN 'Partial' ELSE 'Pending' END, @now, @now FROM Users WHERE UniversityId BETWEEN 4200001 AND 4205000;
INSERT Payments (ChargeId, Amount, PaidAt, RecordedBy, Note, CreatedAt, UpdatedAt)
SELECT ch.Id, 1000, @now, @admin, 'Simulated receipt', @now, @now FROM Charges ch WHERE ch.Status = 'Partial' AND ch.Title = 'Production size tuition';

INSERT Notifications (UserId, Type, Title, Body, Link, ReadAt, CreatedAt, UpdatedAt)
SELECT u.Id, 'General', CONCAT('Simulated notice ', k.k), 'Simulated notification for the load test.', NULL, CASE WHEN k.k = 1 THEN @now END, DATEADD(MINUTE, -k.k, @now), @now
FROM Users u CROSS JOIN (VALUES (1),(2),(3)) k(k) WHERE u.UniversityId BETWEEN 4200001 AND 4205000;

SELECT (SELECT COUNT(*) FROM Users WHERE UniversityId BETWEEN 4200001 AND 4205000) AS students,
       (SELECT COUNT(*) FROM Sections s JOIN Courses c ON c.Id = s.CourseId WHERE c.Code LIKE 'PRD %') AS sections,
       (SELECT COUNT(*) FROM Enrollments) AS enrollments, (SELECT COUNT(*) FROM Charges) AS charges,
       (SELECT COUNT(*) FROM Notifications) AS notifications;
