from test_server import configure
configure()
if __name__=="__main__":
    from app.scanner_worker import main
    main()
