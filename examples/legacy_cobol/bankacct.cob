       IDENTIFICATION DIVISION.
       PROGRAM-ID. BANKACCT.
       AUTHOR. LEGACY-SYSTEMS.
      *****************************************************************
      * BANKING ACCOUNT TRANSACTION PROCESSOR                        *
      * PROCESSES CUSTOMER ACCOUNT DEPOSITS AND WITHDRAWALS          *
      *****************************************************************
       
       ENVIRONMENT DIVISION.
       CONFIGURATION SECTION.
       SOURCE-COMPUTER. IBM-370.
       OBJECT-COMPUTER. IBM-370.
       
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ACCOUNT-FILE ASSIGN TO DISK
               ORGANIZATION IS INDEXED
               ACCESS MODE IS RANDOM
               RECORD KEY IS ACCOUNT-NUMBER
               FILE STATUS IS WS-FILE-STATUS.
           
           SELECT TRANSACTION-FILE ASSIGN TO DISK
               ORGANIZATION IS SEQUENTIAL
               ACCESS MODE IS SEQUENTIAL
               FILE STATUS IS WS-TRANS-STATUS.
       
       DATA DIVISION.
       FILE SECTION.
       FD  ACCOUNT-FILE.
       01  ACCOUNT-RECORD.
           05 ACCOUNT-NUMBER           PIC 9(10).
           05 CUSTOMER-NAME            PIC X(40).
           05 ACCOUNT-TYPE             PIC X(10).
           05 CURRENT-BALANCE          PIC 9(10)V99.
           05 LAST-TRANSACTION-DATE    PIC 9(8).
           05 ACCOUNT-STATUS           PIC X(1).
       
       FD  TRANSACTION-FILE.
       01  TRANSACTION-RECORD.
           05 TRANS-ACCOUNT-NUMBER     PIC 9(10).
           05 TRANS-TYPE               PIC X(1).
           05 TRANS-AMOUNT             PIC 9(8)V99.
           05 TRANS-DATE               PIC 9(8).
           05 TRANS-TIME               PIC 9(6).
           05 OPERATOR-ID              PIC X(8).
       
       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS              PIC XX.
       01  WS-TRANS-STATUS             PIC XX.
       01  WS-EOF-FLAG                 PIC X(1) VALUE 'N'.
       01  WS-TOTAL-AMOUNT             PIC 9(10)V99 VALUE ZERO.
       01  WS-TRANSACTION-COUNT        PIC 9(5) VALUE ZERO.
       01  WS-ERROR-COUNT              PIC 9(5) VALUE ZERO.
       
       01  WS-MESSAGES.
           05 WS-SUCCESS-MSG           PIC X(50) VALUE 
              'TRANSACTION PROCESSED SUCCESSFULLY'.
           05 WS-ERROR-MSG             PIC X(50) VALUE 
              'ERROR PROCESSING TRANSACTION'.
           05 WS-INSUFFICIENT-MSG      PIC X(50) VALUE 
              'INSUFFICIENT FUNDS'.
       
       PROCEDURE DIVISION.
       MAIN-PROCEDURE.
           PERFORM INITIALIZE-PROGRAM.
           PERFORM PROCESS-TRANSACTIONS UNTIL WS-EOF-FLAG = 'Y'.
           PERFORM FINALIZE-PROGRAM.
           STOP RUN.
       
       INITIALIZE-PROGRAM.
           DISPLAY 'BANK ACCOUNT PROCESSOR STARTING...'.
           OPEN INPUT TRANSACTION-FILE.
           OPEN I-O ACCOUNT-FILE.
           IF WS-FILE-STATUS NOT = '00'
               DISPLAY 'ERROR OPENING FILES'
               DISPLAY 'STATUS: ' WS-FILE-STATUS
               STOP RUN
           END-IF.
       
       PROCESS-TRANSACTIONS.
           READ TRANSACTION-FILE
               AT END
                   MOVE 'Y' TO WS-EOF-FLAG
               NOT AT END
                   PERFORM VALIDATE-TRANSACTION
                   IF WS-ERROR-COUNT = 0
                       PERFORM EXECUTE-TRANSACTION
                   END-IF
           END-READ.
       
       VALIDATE-TRANSACTION.
           IF TRANS-TYPE NOT = 'D' AND TRANS-TYPE NOT = 'W'
               DISPLAY 'INVALID TRANSACTION TYPE: ' TRANS-TYPE
               ADD 1 TO WS-ERROR-COUNT
           END-IF.
           
           IF TRANS-AMOUNT <= 0
               DISPLAY 'INVALID AMOUNT: ' TRANS-AMOUNT
               ADD 1 TO WS-ERROR-COUNT
           END-IF.
       
       EXECUTE-TRANSACTION.
           MOVE TRANS-ACCOUNT-NUMBER TO ACCOUNT-NUMBER.
           READ ACCOUNT-FILE
               INVALID KEY
                   DISPLAY 'ACCOUNT NOT FOUND: ' ACCOUNT-NUMBER
                   ADD 1 TO WS-ERROR-COUNT
               NOT INVALID KEY
                   PERFORM PROCESS-ACCOUNT-UPDATE
           END-READ.
       
       PROCESS-ACCOUNT-UPDATE.
           IF ACCOUNT-STATUS NOT = 'A'
               DISPLAY 'ACCOUNT INACTIVE: ' ACCOUNT-NUMBER
               ADD 1 TO WS-ERROR-COUNT
           ELSE
               IF TRANS-TYPE = 'D'
                   PERFORM PROCESS-DEPOSIT
               ELSE
                   PERFORM PROCESS-WITHDRAWAL
               END-IF
           END-IF.
       
       PROCESS-DEPOSIT.
           ADD TRANS-AMOUNT TO CURRENT-BALANCE.
           MOVE TRANS-DATE TO LAST-TRANSACTION-DATE.
           REWRITE ACCOUNT-RECORD
               INVALID KEY
                   DISPLAY 'ERROR UPDATING ACCOUNT'
                   ADD 1 TO WS-ERROR-COUNT
               NOT INVALID KEY
                   ADD 1 TO WS-TRANSACTION-COUNT
                   ADD TRANS-AMOUNT TO WS-TOTAL-AMOUNT
                   DISPLAY 'DEPOSIT SUCCESSFUL: ' ACCOUNT-NUMBER
           END-REWRITE.
       
       PROCESS-WITHDRAWAL.
           IF TRANS-AMOUNT > CURRENT-BALANCE
               DISPLAY WS-INSUFFICIENT-MSG
               DISPLAY 'ACCOUNT: ' ACCOUNT-NUMBER
               DISPLAY 'BALANCE: ' CURRENT-BALANCE
               DISPLAY 'REQUESTED: ' TRANS-AMOUNT
               ADD 1 TO WS-ERROR-COUNT
           ELSE
               SUBTRACT TRANS-AMOUNT FROM CURRENT-BALANCE
               MOVE TRANS-DATE TO LAST-TRANSACTION-DATE
               REWRITE ACCOUNT-RECORD
                   INVALID KEY
                       DISPLAY 'ERROR UPDATING ACCOUNT'
                       ADD 1 TO WS-ERROR-COUNT
                   NOT INVALID KEY
                       ADD 1 TO WS-TRANSACTION-COUNT
                       ADD TRANS-AMOUNT TO WS-TOTAL-AMOUNT
                       DISPLAY 'WITHDRAWAL SUCCESSFUL: ' ACCOUNT-NUMBER
               END-REWRITE
           END-IF.
       
       FINALIZE-PROGRAM.
           CLOSE ACCOUNT-FILE.
           CLOSE TRANSACTION-FILE.
           DISPLAY '----------------------------------------'.
           DISPLAY 'PROCESSING COMPLETE'.
           DISPLAY 'TOTAL TRANSACTIONS: ' WS-TRANSACTION-COUNT.
           DISPLAY 'TOTAL AMOUNT: ' WS-TOTAL-AMOUNT.
           DISPLAY 'ERRORS: ' WS-ERROR-COUNT.
           DISPLAY '----------------------------------------'.
