       IDENTIFICATION DIVISION.
       PROGRAM-ID. CALCINT.
      *****************************************************************
      * INTEREST CALCULATION PROGRAM                                 *
      * CALCULATES MONTHLY INTEREST FOR SAVINGS ACCOUNTS             *
      *****************************************************************
       
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-ACCOUNT-BALANCE          PIC 9(10)V99.
       01  WS-INTEREST-RATE            PIC 99V99.
       01  WS-CALCULATED-INTEREST      PIC 9(8)V99.
       01  WS-NEW-BALANCE              PIC 9(10)V99.
       01  WS-DAYS                     PIC 9(3).
       
       PROCEDURE DIVISION.
       MAIN-PROCEDURE.
           DISPLAY 'INTEREST CALCULATOR'.
           PERFORM INITIALIZE-DATA.
           PERFORM CALCULATE-INTEREST.
           PERFORM DISPLAY-RESULTS.
           STOP RUN.
       
       INITIALIZE-DATA.
           MOVE 10000.00 TO WS-ACCOUNT-BALANCE.
           MOVE 5.25 TO WS-INTEREST-RATE.
           MOVE 30 TO WS-DAYS.
       
       CALCULATE-INTEREST.
           COMPUTE WS-CALCULATED-INTEREST = 
               WS-ACCOUNT-BALANCE * WS-INTEREST-RATE / 100 / 365 * WS-DAYS.
           COMPUTE WS-NEW-BALANCE = 
               WS-ACCOUNT-BALANCE + WS-CALCULATED-INTEREST.
       
       DISPLAY-RESULTS.
           DISPLAY 'ACCOUNT BALANCE: ' WS-ACCOUNT-BALANCE.
           DISPLAY 'INTEREST RATE: ' WS-INTEREST-RATE '%'.
           DISPLAY 'DAYS: ' WS-DAYS.
           DISPLAY 'CALCULATED INTEREST: ' WS-CALCULATED-INTEREST.
           DISPLAY 'NEW BALANCE: ' WS-NEW-BALANCE.
