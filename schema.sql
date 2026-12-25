CREATE DATABASE نظام_الطلبات;
GO
USE نظام_الطلبات;
GO

-- ١) الجداول
CREATE TABLE الزبائن (
    رقم_الزبون INT IDENTITY(1,1) PRIMARY KEY,
    اسم_الزبون NVARCHAR(100) NOT NULL,
    رقم_الهاتف VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE المنتجات (
    رقم_المنتج INT IDENTITY(1,1) PRIMARY KEY,
    اسم_المنتج NVARCHAR(100) NOT NULL UNIQUE,
    اسم_المنتج_انجليزي NVARCHAR(100) NULL,
    السعر DECIMAL(10,2) NOT NULL CHECK (السعر > 0)
);

CREATE TABLE الطلبات (
    رقم_الطلب INT IDENTITY(1,1) PRIMARY KEY,
    رقم_الزبون INT NOT NULL REFERENCES الزبائن(رقم_الزبون),
    تاريخ_الطلب DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    الحالة NVARCHAR(20) NOT NULL DEFAULT N'جديد'
        CHECK (الحالة IN (N'جديد', N'قيد التنفيذ', N'مكتمل', N'ملغي'))
);

CREATE TABLE تفاصيل_الطلب (
    رقم_الطلب INT NOT NULL REFERENCES الطلبات(رقم_الطلب) ON DELETE CASCADE,
    رقم_المنتج INT NOT NULL REFERENCES المنتجات(رقم_المنتج),
    الكمية INT NOT NULL CHECK (الكمية > 0),
    سعر_البيع DECIMAL(10,2) NOT NULL,   -- السعر وقت البيع
    الإجمالي AS (الكمية * سعر_البيع),    -- يتحسب تلقائيا
    PRIMARY KEY (رقم_الطلب, رقم_المنتج)
);
GO

-- ٢) قائمة الأصناف التي في الشاشة قبل الحفظ
CREATE TYPE أصناف_الطلب AS TABLE (
    رقم_المنتج INT PRIMARY KEY,
    الكمية INT NOT NULL CHECK (الكمية > 0)
);
GO

-- ٣) زر (زبون جديد)
CREATE PROCEDURE إضافة_زبون
    @الاسم NVARCHAR(100),
    @الهاتف VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO الزبائن (اسم_الزبون, رقم_الهاتف) VALUES (@الاسم, @الهاتف);
    SELECT SCOPE_IDENTITY() AS رقم_الزبون;
END;
GO

-- ٤) زر (حفظ الطلب): يحفظ كل شي أو لا شي
CREATE PROCEDURE حفظ_الطلب
    @رقم_الزبون INT,
    @الأصناف أصناف_الطلب READONLY
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF NOT EXISTS (SELECT 1 FROM @الأصناف)
        THROW 50001, N'الطلب فارغ', 1;

    BEGIN TRANSACTION;

    INSERT INTO الطلبات (رقم_الزبون) VALUES (@رقم_الزبون);
    DECLARE @رقم_الطلب INT = SCOPE_IDENTITY();

    INSERT INTO تفاصيل_الطلب (رقم_الطلب, رقم_المنتج, الكمية, سعر_البيع)
    SELECT @رقم_الطلب, م.رقم_المنتج, ص.الكمية, م.السعر
    FROM @الأصناف AS ص
    JOIN المنتجات AS م ON م.رقم_المنتج = ص.رقم_المنتج;

    IF @@ROWCOUNT <> (SELECT COUNT(*) FROM @الأصناف)
        THROW 50002, N'يوجد منتج غير معروف', 1;

    COMMIT TRANSACTION;
    SELECT @رقم_الطلب AS رقم_الطلب;
END;
GO

-- ٥) تغيير الحالة (ومنها الإلغاء بعد الحفظ)
CREATE PROCEDURE تغيير_حالة_الطلب
    @رقم_الطلب INT,
    @الحالة NVARCHAR(20)
AS
BEGIN
    UPDATE الطلبات SET الحالة = @الحالة WHERE رقم_الطلب = @رقم_الطلب;
END;
GO

-- ٦) عرض الطلب كما في الرسمة
CREATE VIEW عرض_الطلبات AS
SELECT ط.رقم_الطلب, ز.اسم_الزبون, م.اسم_المنتج, م.اسم_المنتج_انجليزي, ت.الكمية,
       ت.سعر_البيع, ت.الإجمالي,
       SUM(ت.الإجمالي) OVER (PARTITION BY ط.رقم_الطلب) AS إجمالي_الطلب,
       ط.الحالة
FROM الطلبات AS ط
JOIN الزبائن AS ز ON ز.رقم_الزبون = ط.رقم_الزبون
JOIN تفاصيل_الطلب AS ت ON ت.رقم_الطلب = ط.رقم_الطلب
JOIN المنتجات AS م ON م.رقم_المنتج = ت.رقم_المنتج;
GO

-- ٧) تجربة
INSERT INTO المنتجات (اسم_المنتج, اسم_المنتج_انجليزي, السعر) VALUES (N'تيشيرت', N'T-Shirt', 30);
EXEC إضافة_زبون @الاسم = N'أحمد', @الهاتف = '0910000000';

DECLARE @سلة أصناف_الطلب;
INSERT INTO @سلة (رقم_المنتج, الكمية) VALUES (1, 2);
EXEC حفظ_الطلب @رقم_الزبون = 1, @الأصناف = @سلة;

SELECT * FROM عرض_الطلبات;   -- الإجمالي = 60
SELECT * FROM الطلبات WHERE رقم_الطلب = 2;
SELECT * FROM تفاصيل_الطلب WHERE رقم_الطلب = 2;